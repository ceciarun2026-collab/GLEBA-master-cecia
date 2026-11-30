"""API HTTP para confirmar el numero contable SAP de una factura."""
"""API HTTP para confirmar el numero contable SAP de una factura."""

import logging
import traceback
import uuid
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from shared.functions.importaciones_api import router as importaciones_router
from shared.client_creation import ApiClients, create_api_clients
from shared.basic_auth import build_basic_auth_dependency

fastapi_app = FastAPI()
fastapi_app.include_router(importaciones_router)


@fastapi_app.exception_handler(RequestValidationError)
async def _validation_error_handler(request: Request, exc: RequestValidationError):
    # SAP espera 400 cuando el JSON es inválido; el resto de rutas mantiene 422.
    if request.url.path.startswith("/importaciones"):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": jsonable_encoder(exc.errors())},
        )
    return await request_validation_exception_handler(request, exc)

logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("azure.core").setLevel(logging.WARNING)
logging.getLogger("azure.identity").setLevel(logging.WARNING)
logging.getLogger("azure.keyvault").setLevel(logging.WARNING)


def _require_basic_auth(request: Request) -> None:
    clients = create_api_clients()
    build_basic_auth_dependency(
        clients.api_auth_username,
        clients.api_auth_password,
    )(request)


class RenameInvoiceRequest(BaseModel):
    unique_invoice_id: str = Field(..., min_length=1)
    numero_contable_sap: str = Field(..., min_length=1)

    @field_validator("unique_invoice_id", "numero_contable_sap", mode="before")
    @classmethod
    def strip_value(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("numero_contable_sap")
    @classmethod
    def validate_sap_number(cls, value: str) -> str:
        if not value.isdigit():
            raise ValueError("numero_contable_sap debe contener solo digitos")
        return value


class RenameInvoiceResponse(BaseModel):
    unique_invoice_id: str
    numero_contable_sap: str
    status: str
    one_drive_url: str
    idempotent: bool


def get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_request_id(request: Request) -> str:
    return request.headers.get("x-request-id") or uuid.uuid4().hex


def _serialize_value(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, list):
        return [_serialize_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _serialize_value(item) for key, item in value.items()}
    return value


def _register_api_error(*, healthcheck_client, source: str, error_type: str,
                        error_message: str, endpoint: str, method: str,
                        status_code: int, client_ip: str, request_id: str,
                        payload=None, exception: Exception | None = None) -> None:
    error_payload = {
        "source": source, "error_type": error_type, "error_message": error_message,
        "endpoint": endpoint, "method": method, "status_code": status_code,
        "client_ip": client_ip, "request_id": request_id,
    }
    if payload is not None:
        error_payload["payload"] = _serialize_value(payload)
    if exception is not None:
        error_payload["traceback"] = traceback.format_exc()
        error_payload["exception_class"] = exception.__class__.__name__
    try:
        healthcheck_client.create_entity("healthcheckerrors_table", error_payload)
    except Exception:
        logging.exception("Error registrando fallo en healthcheck request_id=%s", request_id)


def _response(payload: RenameInvoiceRequest, entity: dict, *, idempotent: bool):
    return RenameInvoiceResponse(
        unique_invoice_id=payload.unique_invoice_id,
        numero_contable_sap=payload.numero_contable_sap,
        status="PROCESADO",
        one_drive_url=entity.get("one_drive_url", ""),
        idempotent=idempotent,
    )


def _process_invoice(payload: RenameInvoiceRequest, clients: ApiClients):
    unique_entity = clients.table_unique_invoices_mail.get_entity(
        partition_key="FACTURA", 
        row_key=payload.unique_invoice_id
    )
    if unique_entity is None:
        raise HTTPException(404, "Factura no encontrada en uniquemailinvoices")

    invoice_id = unique_entity.get("invoice_id")
    message_id = unique_entity.get("message_id")
    if not invoice_id or not message_id:
        raise RuntimeError("La entidad de uniquemailinvoices no contiene invoice_id o message_id")

    invoice_entity = clients.table_invoices_mail.get_entity(
        partition_key = message_id, 
        row_key = invoice_id
    )
    if invoice_entity is None:
        raise HTTPException(404, "Factura no encontrada en mailinvoices")

    current_status = invoice_entity.get("status")
    stored_sap_number = str(invoice_entity.get("numero_contable_sap") or "").strip()
    if current_status == "PROCESADO":
        if stored_sap_number == payload.numero_contable_sap:
            return _response(payload, invoice_entity, idempotent=True)
        raise HTTPException(409, "La factura ya fue procesada con otro numero contable SAP")
    if current_status != "ENVIADO_SAP":
        raise HTTPException(409, f"La factura no esta en ENVIADO_SAP (estado actual: {current_status})")

    one_drive_url = str(invoice_entity.get("one_drive_url") or "").strip()
    if not one_drive_url:
        raise HTTPException(422, "La factura no tiene one_drive_url")

    renamed_item = clients.graph_drive.rename_file_from_url(
        access_token=clients.auth_graph.get_access_token(),
        one_drive_url=one_drive_url,
        new_base_name=payload.numero_contable_sap,
    )
    updated_url = renamed_item.get("webUrl")
    if not updated_url:
        raise RuntimeError("Graph no devolvio webUrl despues del renombre")

    updated_entity = clients.table_invoices_mail.update_entity(
        partition_key =message_id, 
        row_key = invoice_id,
        fields = {
            "one_drive_url": updated_url, 
            "numero_contable_sap": payload.numero_contable_sap,
            "status": "PROCESADO"
        },
    )
    logging.info(
        f"Factura renombrada y actualizada en Table Storage: unique_invoice_id=%s, numero_contable_sap=%s",
        payload.unique_invoice_id,
        payload.numero_contable_sap
    )
    return _response(payload, updated_entity, idempotent=False)


@fastapi_app.post("/api/renombrar-factura", response_model=RenameInvoiceResponse)
def rename_invoice(
    payload: RenameInvoiceRequest,
    request: Request,
    _authenticated: None = Depends(_require_basic_auth),
):
    client_ip = get_client_ip(request)
    request_id = get_request_id(request)
    endpoint = "/api/renombrar-factura"
    try:
        return _process_invoice(payload, create_api_clients())
    except HTTPException:
        raise
    except Exception as exc:
        logging.exception("Error procesando factura request_id=%s", request_id)
        try:
            _register_api_error(
                healthcheck_client=create_api_clients().healthcheck_errors,
                source="API", error_type="SAP_INVOICE_PROCESSING_ERROR",
                error_message=str(exc), endpoint=endpoint, method="POST", status_code=500,
                client_ip=client_ip, request_id=request_id, payload=payload, exception=exc,
            )
        except Exception:
            logging.exception("No se pudo registrar healthcheck request_id=%s", request_id)
        raise HTTPException(500, "Error procesando la factura") from exc
