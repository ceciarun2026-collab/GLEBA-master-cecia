import json
import logging
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient

from arca_scraper.config import env_bool
from arca_scraper.senasa_importacion import run_importacion_scraper
from shared.functions.sap_callback import send_sap_result

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logging.getLogger("azure").setLevel(logging.WARNING)
logger = logging.getLogger("senasa.queue_worker")


def read_message_body(message) -> dict:
    body = message.body
    raw = body if isinstance(body, bytes) else b"".join(body)
    return json.loads(raw.decode("utf-8"))


def build_callback_result(result: dict) -> dict:
    """Traduce lo que devolvió el scraper al formato del callback de SAP."""
    movement_id = str(result.get("movementId") or "").strip()
    submitted = result.get("submitted") is True
    return {
        "movimiento": submitted and bool(movement_id),
        "movementId": movement_id,
        "mensaje": str(
            result.get("mensaje")
            or ("Formulario completado (modo prueba, sin declarar)."
                if not submitted else "Importación declarada.")
        ),
    }


def main() -> int:
    namespace = os.environ["POST_INVOICES_SERVICE_BUS__fullyQualifiedNamespace"]
    queue_name = os.environ["SCRAPER_REQUEST_QUEUE"]

    credential = DefaultAzureCredential()
    try:
        with ServiceBusClient(
            fully_qualified_namespace=namespace,
            credential=credential,
        ) as client, client.get_queue_receiver(
            queue_name=queue_name, max_wait_time=10
        ) as receiver:
            messages = receiver.receive_messages(max_message_count=1, max_wait_time=10)
            if not messages:
                logger.info("No había mensajes pendientes en la cola.")
                return 0

            message = messages[0]
            try:
                payload = read_message_body(message)
            except Exception:
                logger.exception("Mensaje con JSON inválido.")
                receiver.dead_letter_message(message, reason="InvalidJson")
                return 1

            execution_id = payload.get("execution_id", "sin-id")
            event_type = payload.get("event_type")
            request_data = payload.get("request", payload)

            # 1) Ejecutar el scraper (una sola vez por mensaje).
            try:
                if event_type not in {"productId", "productCodeId"}:
                    raise ValueError(f"Tipo de evento inválido: {event_type!r}")

                result = run_importacion_scraper(
                    event_type=event_type,
                    payload=request_data,
                    headless=env_bool("HEADLESS", default=True),
                )
                logger.info(
                    "Scraper terminó. execution_id=%s form_filled=%s submitted=%s",
                    execution_id, result.get("form_filled"), result.get("submitted"),
                )
                callback_result = build_callback_result(result)
            except Exception as exc:
                logger.exception("Falló el scraper. execution_id=%s", execution_id)
                callback_result = {
                    "movimiento": False,
                    "movementId": "",
                    "mensaje": f"Scraper no completado: {type(exc).__name__}: {exc}"[:500],
                }

            # 2) Avisar a SAP. Si CPI falla, el mensaje va a dead-letter para
            #    NO volver a ejecutar el scraper (evita declarar dos veces).
            try:
                send_sap_result(request_data, callback_result)
            except Exception as exc:
                logger.exception("Falló el callback a CPI. execution_id=%s", execution_id)
                receiver.dead_letter_message(
                    message,
                    reason="SapCallbackFailed",
                    error_description=str(exc)[:1000],
                )
                return 1

            receiver.complete_message(message)
            logger.info("Resultado enviado a CPI y mensaje confirmado. execution_id=%s",
                        execution_id)
            return 0
    finally:
        credential.close()


if __name__ == "__main__":
    sys.exit(main())
