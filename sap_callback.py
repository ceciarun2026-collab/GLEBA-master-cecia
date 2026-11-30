import logging
import os

import requests

logger = logging.getLogger(__name__)


def _callback_credentials() -> tuple[str, str] | None:
    """Usuario/clave del callback: primero variables de entorno, luego Key Vault."""
    username = os.getenv("SAP_CALLBACK_USERNAME")
    password = os.getenv("SAP_CALLBACK_PASSWORD")

    if bool(username) != bool(password):
        raise RuntimeError(
            "Configura juntos SAP_CALLBACK_USERNAME y SAP_CALLBACK_PASSWORD."
        )
    if username and password:
        return username, password

    # Mismo origen que usa callback_smoke_test.py
    vault_url = os.getenv("KEY-VAULT-URL")
    if vault_url:
        from azure.identity import DefaultAzureCredential
        from azure.keyvault.secrets import SecretClient

        client = SecretClient(vault_url=vault_url, credential=DefaultAzureCredential())
        return (
            client.get_secret("SAP-CALLBACK-USERNAME").value,
            client.get_secret("SAP-CALLBACK-PASSWORD").value,
        )

    raise RuntimeError(
        "No hay credenciales para el callback de SAP "
        "(ni variables SAP_CALLBACK_* ni KEY-VAULT-URL)."
    )


def send_sap_result(request_data: dict, result: dict) -> None:
    """Envía a SAP CPI el resultado final de una importación."""

    url = (os.getenv("SAP_CALLBACK_URL") or "").strip()
    if not url:
        raise RuntimeError("Falta configurar SAP_CALLBACK_URL.")

    registro = {
        "mjahr": request_data["mjahr"],
        "mblnr": request_data["mblnr"],
        "posicion": request_data["posicion"],
        "movimiento": bool(result.get("movimiento")),
        "movementId": str(result.get("movementId") or ""),
        "mensaje": str(result.get("mensaje") or "")[:500],
    }

    logger.info("Enviando callback a CPI url=%s registro=%s", url, registro)
    response = requests.post(
        url,
        json={"registros": [registro]},
        auth=_callback_credentials(),
        timeout=30,
    )
    logger.info("CPI respondió HTTP %s", response.status_code)

    if not response.ok:
        # Deja en el log la URL exacta y el inicio del cuerpo para diagnosticar.
        raise RuntimeError(
            f"CPI rechazó el callback HTTP {response.status_code} url={url} "
            f"body={response.text[:300]!r}"
        )
