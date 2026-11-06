"""Prueba de integracion: publica un evento real en Azure Service Bus.

Uso:
    python -m test.integration.test_service_bus

Requiere DefaultAzureCredential (por ejemplo, ``az login``) y las variables
SERVICE-BUS-NAMESPACE y SERVICE-BUS-QUEUE en ``.env``.
"""
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from app.service_bus import EVENT_NAME, publish_entities_uploaded


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")
    required_settings = ("SERVICE-BUS-NAMESPACE", "SERVICE-BUS-QUEUE")
    missing_settings = [name for name in required_settings if not os.getenv(name)]
    if missing_settings:
        raise RuntimeError(
            "Faltan variables de entorno para la prueba: "
            + ", ".join(missing_settings)
        )

    run_id = f"integration-{uuid4()}"
    payload = publish_entities_uploaded(
        uploaded_count=0,
        days_lookback=0,
        table_name=os.getenv("TABLE-ARCA-INVOICES", "arcainvoices"),
        run_id=run_id,
    )
    if payload["event"] != EVENT_NAME or payload["run_id"] != run_id:
        raise AssertionError(f"Payload inesperado: {payload}")

    print("Mensaje publicado correctamente en Azure Service Bus.")
    print(f"Namespace: {os.environ['SERVICE-BUS-NAMESPACE']}")
    print(f"Cola: {os.environ['SERVICE-BUS-QUEUE']}")
    print(f"run_id: {run_id}")


if __name__ == "__main__":
    main()
