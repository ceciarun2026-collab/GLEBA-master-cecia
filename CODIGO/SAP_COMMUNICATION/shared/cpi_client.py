"""Cliente HTTP para los endpoints de SAP CPI."""

from dataclasses import dataclass
import logging
from typing import Any

import requests


logger = logging.getLogger(__name__)


class CpiHttpError(RuntimeError):
    """CPI rechazo la solicitud HTTP y el mensaje debe reintentarse."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"CPI HTTP {status_code}: {message}")
        self.status_code = status_code


class CpiResponseError(RuntimeError):
    """CPI respondio, pero el contrato de respuesta no es valido."""


@dataclass(frozen=True, kw_only=True)
class CpiClientConfig:
    endpoint_arca: str
    endpoint_mail: str
    client_id: str
    client_secret: str
    timeout: int = 30


class CpiClient:
    def __init__(self, config: CpiClientConfig) -> None:
        for name, endpoint in (
            ("SAP_ENDPOINT_ARCA", config.endpoint_arca),
            ("SAP_ENDPOINT_MAIL", config.endpoint_mail),
        ):
            if not endpoint.startswith("https://"):
                raise ValueError(f"{name} debe usar HTTPS")
        if not config.client_id or not config.client_secret:
            raise ValueError("Las credenciales CPI son obligatorias")
        self._config = config

    def send_arca_records(self, payload: dict[str, Any]) -> dict[str, Any]:
        logger.info("CPI ARCA: iniciando envio de registros=%s", len(payload.get("registros", [])))
        return self._post(self._config.endpoint_arca, payload)

    def send_mail_records(self, payload: dict[str, Any]) -> dict[str, Any]:
        logger.info("CPI Mail: iniciando envio de registros=%s", len(payload.get("Registros", [])))
        return self._post(self._config.endpoint_mail, payload)

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = requests.post(
                endpoint,
                json=payload,
                auth=(self._config.client_id, self._config.client_secret),
                headers={"Content-Type": "application/json"},
                timeout=self._config.timeout,
                verify=True,
            )
        except requests.RequestException:
            logger.exception("CPI: fallo tecnico durante la solicitud HTTP")
            raise
        logger.info("CPI: respuesta HTTP recibida status=%s", response.status_code)
        try:
            response.raise_for_status()
        except requests.HTTPError as error:
            logger.error("CPI: envio rechazado status=%s", response.status_code)
            raise CpiHttpError(response.status_code, "respuesta HTTP no exitosa") from error
        except Exception:
            raise

        try:
            result = response.json()
        except (ValueError, TypeError) as error:
            logger.error("CPI: respuesta HTTP 200 con JSON invalido")
            raise CpiResponseError("La respuesta de CPI no es un JSON valido") from error

        if not isinstance(result, dict):
            logger.error("CPI: respuesta HTTP 200 no es un objeto JSON")
            raise CpiResponseError("La respuesta de CPI debe ser un objeto JSON")

        required_fields = {"procesados", "omitidos", "con_error", "errores", "omitidos_ids"}
        if set(result) != required_fields:
            logger.error("CPI: respuesta HTTP 200 con contrato incompleto")
            raise CpiResponseError("La respuesta de CPI no contiene el contrato esperado")

        for field in ("procesados", "omitidos", "con_error"):
            if isinstance(result[field], bool) or not isinstance(result[field], int):
                logger.error("CPI: contador invalido campo=%s", field)
                raise CpiResponseError(f"El campo CPI {field} debe ser entero")

        for field in ("errores", "omitidos_ids"):
            if not isinstance(result[field], list) or not all(
                isinstance(item, str) and item.strip() for item in result[field]
            ):
                logger.error("CPI: lista invalida campo=%s", field)
                raise CpiResponseError(f"El campo CPI {field} debe ser una lista de strings")

        logger.info(
            "CPI: resultado de negocio procesados=%s omitidos=%s con_error=%s",
            result["procesados"], result["omitidos"], result["con_error"],
        )
        return result
