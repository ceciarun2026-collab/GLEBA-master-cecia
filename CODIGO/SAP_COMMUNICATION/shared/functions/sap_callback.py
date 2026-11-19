import os

import requests


def send_sap_result(request_data: dict, result: dict) -> None:
    """Envía a SAP el resultado final de una importación."""

    url = os.getenv("SAP_CALLBACK_URL")
    if not url:
        raise RuntimeError("Falta configurar SAP_CALLBACK_URL.")

    username = os.getenv("SAP_CALLBACK_USERNAME")
    password = os.getenv("SAP_CALLBACK_PASSWORD")

    if bool(username) != bool(password):
        raise RuntimeError(
            "Configura juntos SAP_CALLBACK_USERNAME y SAP_CALLBACK_PASSWORD, "
            "o deja ambos vacíos."
        )

    auth = (username, password) if username and password else None

    registro = {
        "mjahr": request_data["mjahr"],
        "mblnr": request_data["mblnr"],
        "posicion": request_data["posicion"],
        "movimiento": bool(result["movimiento"]),
        "movementId": str(result.get("movementId") or ""),
        "mensaje": str(result.get("mensaje") or ""),
    }

    response = requests.post(
        url,
        json={"registros": [registro]},
        auth=auth,
        timeout=30,
    )
    response.raise_for_status()