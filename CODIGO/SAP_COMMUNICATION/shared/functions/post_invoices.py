"""Procesamiento comun de facturas recibidas por las colas post-invoices."""

import json
import logging
from collections.abc import Callable, Mapping
from typing import Any, Literal

from shared.client_creation import ServiceBusClients
from shared.cpi_client import CpiHttpError, CpiResponseError


logger = logging.getLogger(__name__)


PostInvoicesSource = Literal["arca", "mail"]

ARCA_RECORD_FIELDS = (
    "fecha_de_emision",
    "tipo_de_comprobante",
    "punto_de_venta",
    "numero_desde",
    "numero_hasta",
    "cod_autorizacion",
    "tipo_doc_emisor",
    "nro_doc_emisor",
    "denominacion_emisor",
    "tipo_doc_receptor",
    "nro_doc_receptor",
    "tipo_cambio",
    "moneda",
    "imp_neto_gravado_iva_0",
    "iva_2_5",
    "imp_neto_gravado_iva_2_5",
    "iva_5",
    "imp_neto_gravado_iva_5",
    "iva_10_5",
    "imp_neto_gravado_iva_10_5",
    "iva_21",
    "imp_neto_gravado_iva_21",
    "iva_27",
    "imp_neto_gravado_iva_27",
    "imp_neto_gravado_total",
    "imp_neto_no_gravado",
    "imp_op_exentas",
    "otros_tributos",
    "total_iva",
    "imp_total",
    "unique_invoice_id",
    "status",
)

MAIL_RECORD_FIELDS = (
    "contabilizacion_fi",
    "cae",
    "cantidad_monto_total",
    "clasificacion_del_receptor",
    "codigo",
    "condicion_frente_al_iva_emisor",
    "condicion_frente_al_iva_receptor",
    "cuit_del_emisor",
    "cuit_del_receptor",
    "divisa_monto_total",
    "fecha_de_emision",
    "invoice_ind",
    "items_factura",
    "iva_2_5",
    "iva_5",
    "iva_10_5",
    "iva_21",
    "iva_27",
    "letra_de_codigo_de_factura",
    "nombre_del_emisor",
    "nombre_del_receptor",
    "numero_de_comprobante",
    "numero_de_factura_primario",
    "numero_de_factura_secundarios",
    "numero_de_remito",
    "one_drive_url",
    "orden_de_compra",
    "percepciones",
    "punto_de_venta",
    "status",
    "subtotal_importe_neto_gravado",
    "subtotal_neto_gravado_iva_2_5",
    "subtotal_neto_gravado_iva_5",
    "subtotal_neto_gravado_iva_10_5",
    "subtotal_neto_gravado_iva_21",
    "subtotal_neto_gravado_iva_27",
    "subtotal_importe_neto_no_gravado",
    "subtotal_excento",
    "tasa_de_cambio",
    "tipo_de_factura",
    "total_otros_impuestos_o_tributos",
    "items_otros_impuestos_o_tributos",
    "unique_invoice_id",
    "numero_de_boleta",
    "numero_de_poliza"
)

MAIL_STRUCTURED_FIELDS = {
    "contabilizacion_fi": dict,
    "items_factura": list,
    "numero_de_remito": list,
    "numero_de_factura_secundarios": list,
    "orden_de_compra": list,
    "percepciones": list,
    "items_otros_impuestos_o_tributos": list,
}


def _require_mail_keys(payload: Any) -> tuple[str, str]:
    if not isinstance(payload, Mapping):
        raise ValueError("El mensaje de mail debe ser un objeto JSON")
    partition_key = payload.get("partition_key")
    row_key = payload.get("row_key")
    if not isinstance(partition_key, str) or not partition_key.strip():
        raise ValueError("El mensaje de mail requiere partition_key")
    if not isinstance(row_key, str) or not row_key.strip():
        raise ValueError("El mensaje de mail requiere row_key")
    return partition_key.strip(), row_key.strip()


def _pending_mail_invoice(payload: Any) -> tuple[tuple[str, str], dict[str, Any]]:
    partition_key, row_key = _require_mail_keys(payload)
    records = payload.get("Registros")
    if not isinstance(records, list) or not records:
        raise ValueError("El mensaje de mail requiere un array Registros no vacio")
    if any(not isinstance(record, Mapping) for record in records):
        raise ValueError("Cada elemento de Registros debe ser un objeto JSON")
    return (partition_key, row_key), {
        "Registros": [_normalize_mail_record(dict(record)) for record in records]
    }


def _pending_arca_invoices(clients: ServiceBusClients) -> list[dict[str, Any]]:
    entities = clients.table_invoices_arca.get_invoices_pendiente()
    logger.info("ARCA: consulta de pendientes completada entidades=%s", len(entities))
    return entities


def _build_arca_payload(entities: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "registros": [
            {
                field: (
                    entity.get("RowKey")
                    if field == "unique_invoice_id" and entity.get("RowKey") is not None
                    else entity.get(field) if entity.get(field) is not None else ""
                )
                for field in ARCA_RECORD_FIELDS
            }
            for entity in entities
        ]
    }


def _deserialize_mail_field(field: str, value: Any) -> Any:
    """Convierte estructuras serializadas por Table Storage al contrato CPI."""
    expected_type = MAIL_STRUCTURED_FIELDS[field]
    empty_value = {} if expected_type is dict else []
    if value is None or value == "":
        return empty_value
    if isinstance(value, expected_type):
        return value
    if not isinstance(value, str):
        raise ValueError(
            f"El campo Mail {field} debe ser JSON serializado o {expected_type.__name__}"
        )
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as error:
        raise ValueError(f"El campo Mail {field} contiene JSON invalido") from error
    if not isinstance(parsed, expected_type):
        raise ValueError(
            f"El campo Mail {field} debe deserializarse como {expected_type.__name__}"
        )
    return parsed


def _normalize_mail_record(entity: dict[str, Any]) -> dict[str, Any]:
    record = {
        field: entity.get(field) if entity.get(field) is not None else ""
        for field in MAIL_RECORD_FIELDS
    }
    for field in MAIL_STRUCTURED_FIELDS:
        record[field] = _deserialize_mail_field(field, record[field])
    return record


def _build_mail_payload(entities: list[dict[str, Any]]) -> dict[str, Any]:
    """Construye el contrato CPI específico para facturas Mail."""
    return {
        "Registros": [_normalize_mail_record(entity) for entity in entities]
    }


class CpiBusinessError(RuntimeError):
    """CPI recibio el lote, pero reporto facturas con error."""


def _invoice_id(entity: Mapping[str, Any], source: PostInvoicesSource) -> str:
    """Obtiene el identificador CPI desde RowKey para ARCA o desde el registro Mail."""
    value = entity.get("RowKey") if source == "arca" else entity.get("unique_invoice_id")
    return str(value or "").strip()


def _invoice_ids(entities: list[dict[str, Any]], source: PostInvoicesSource) -> list[str]:
    """Obtiene los identificadores que se enviaran a CPI/SAP para logging."""
    return [_invoice_id(entity, source) for entity in entities]


def _apply_cpi_result(
    source: PostInvoicesSource,
    entities: list[dict[str, Any]],
    result: Mapping[str, Any],
    clients: ServiceBusClients,
) -> dict[str, Any]:
    """Valida el resultado CPI y actualiza solo las facturas procesadas."""
    expected_ids = [_invoice_id(entity, source) for entity in entities]
    if any(not invoice_id for invoice_id in expected_ids) or len(set(expected_ids)) != len(expected_ids):
        raise ValueError("Las entidades enviadas deben tener unique_invoice_id unico")

    errors = [str(invoice_id).strip() for invoice_id in result["errores"]]
    omitted = [str(invoice_id).strip() for invoice_id in result["omitidos_ids"]]
    expected_set = set(expected_ids)
    error_set = set(errors)
    omitted_set = set(omitted)

    if error_set & omitted_set or not error_set <= expected_set or not omitted_set <= expected_set:
        raise ValueError("CPI devolvio IDs de error u omitidos que no pertenecen al lote")

    processed_set = expected_set - error_set - omitted_set
    if (
        result["procesados"] != len(processed_set)
        or result["omitidos"] != len(omitted_set)
        or result["con_error"] != len(error_set)
        or result["procesados"] + result["omitidos"] + result["con_error"] != len(expected_set)
    ):
        raise ValueError("Los contadores de CPI no coinciden con los IDs del lote")

    processed_entities = [
        entity for entity in entities
        if _invoice_id(entity, source) in processed_set
    ]
    logger.info(
        "%s: resultado CPI clasificado total=%s procesadas=%s omitidas=%s con_error=%s",
        source.upper(), len(entities), len(processed_entities),
        len(omitted_set), len(error_set),
    )
    _mark_entities_sent(source, processed_entities, clients)

    if error_set:
        raise CpiBusinessError(
            f"CPI reporto errores para: {', '.join(errors)}"
        )

    return dict(result)


def _send_arca_batches(
    entities: list[dict[str, Any]],
    sender: Callable[[dict[str, Any]], Mapping[str, Any]],
    clients: ServiceBusClients,
) -> dict[str, int]:
    """Envía lotes ARCA y divide en envíos unitarios si falla un lote."""
    batch_size = clients.arca_batch_size
    if not isinstance(batch_size, int) or batch_size <= 0:
        raise ValueError("arca_batch_size debe ser un entero positivo")

    batches_sent = 0
    unitary_fallbacks = 0
    logger.info(
        "Entidades ARCA pendientes: %s; tamaño de lote: %s",
        len(entities),
        batch_size,
    )
    for start in range(0, len(entities), batch_size):
        batch = entities[start:start + batch_size]
        batch_payload = _build_arca_payload(batch)
        batch_number = start // batch_size + 1
        logger.info(
            "ARCA: lote preparado numero=%s inicio=%s cantidad=%s unique_invoice_ids=%s",
            batch_number, start, len(batch), _invoice_ids(batch, "arca"),
        )
        try:
            logger.info(
                "ARCA: enviando lote numero=%s unique_invoice_ids=%s",
                batch_number,
                _invoice_ids(batch, "arca"),
            )
            result = sender(batch_payload)
            logger.info("ARCA: lote numero=%s recibido por CPI", batch_number)
            _apply_cpi_result("arca", batch, result, clients)
        except CpiHttpError:
            logger.exception("ARCA: CPI rechazo el lote; se reintentara el mensaje")
            raise
        except CpiBusinessError:
            raise
        except CpiResponseError:
            raise
        except ValueError:
            raise
        except Exception:
            logging.exception(
                "Falló el envío del lote ARCA; se intentará entidad por entidad"
            )
            for entity in batch:
                logger.info(
                    "ARCA: enviando factura individual unique_invoice_id=%s",
                    _invoice_id(entity, "arca"),
                )
                result = sender(_build_arca_payload([entity]))
                _apply_cpi_result("arca", [entity], result, clients)
            unitary_fallbacks += len(batch)
            continue

        batches_sent += 1

    summary = {
        "total_entities": len(entities),
        "batch_size": batch_size,
        "batches_sent": batches_sent,
        "unitary_fallbacks": unitary_fallbacks,
    }
    logger.info("ARCA: procesamiento completado resumen=%s", summary)
    return summary


def _mark_entities_sent(source: PostInvoicesSource, entities: list[dict[str, Any]], clients: ServiceBusClients) -> None:
    client = clients.table_invoices_arca if source == "arca" else clients.table_invoices_mail
    next_status = "PROCESADO" if source == "arca" else "ENVIADO_SAP"
    logger.info(
        "%s: iniciando actualizacion de estados cantidad=%s nuevo_status=%s",
        source.upper(), len(entities), next_status,
    )
    for entity in entities:
        partition_key = entity.get("PartitionKey")
        row_key = entity.get("RowKey")
        if not partition_key or not row_key:
            raise ValueError("La entidad no contiene PartitionKey o RowKey")
        client.update_entity(
            partition_key=partition_key,
            row_key=row_key,
            fields={"status": next_status}
        )
    logger.info("%s: actualizacion de estados completada", source.upper())


def process_post_invoices(
    *,
    source: PostInvoicesSource,
    message_payload: Any,
    clients: ServiceBusClients,
    send_payload: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Construye el lote, lo envia y actualiza el estado de sus entidades."""
    logger.info("%s: inicio de procesamiento post-invoices", source.upper())
    if source == "arca":
        entities = _pending_arca_invoices(clients)
        if not entities:
            logger.info("ARCA: no hay facturas pendientes; no se realiza envio")
        sender = send_payload or clients.cpi.send_arca_records
        return _send_arca_batches(entities, sender, clients)
    elif source == "mail":
        (partition_key, row_key), outbound_payload = _pending_mail_invoice(message_payload)
        logger.info(
            "MAIL: payload validado partition_key=%s row_key=%s registros=%s",
            partition_key, row_key, len(outbound_payload["Registros"]),
        )
        sender = send_payload or clients.cpi.send_mail_records
    else:
        raise ValueError(f"Origen post-invoices no soportado: {source}")

    entity = {
        "PartitionKey": partition_key,
        "RowKey": row_key,
        **outbound_payload["Registros"][0],
    }
    logger.info(
        "MAIL: enviando factura a CPI unique_invoice_id=%s",
        _invoice_id(entity, "mail"),
    )
    result = sender(outbound_payload)
    logger.info("MAIL: respuesta CPI recibida")
    _apply_cpi_result("mail", [entity], result, clients)
    logger.info("MAIL: procesamiento post-invoices completado")
    return outbound_payload
