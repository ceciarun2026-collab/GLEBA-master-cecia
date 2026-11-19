import json
from datetime import datetime, timezone
from uuid import uuid4

from azure.identity import DefaultAzureCredential
from azure.servicebus import ServiceBusClient, ServiceBusMessage

from arca_scraper.config import get_required_env


EVENT_NAME = "arca_scraper.entities_uploaded"


def publish_entities_uploaded(*, uploaded_count: int, days_lookback: int, table_name: str, run_id: str | None = None) -> dict[str, object]:
    namespace = get_required_env("SERVICE-BUS-NAMESPACE")
    queue_name = get_required_env("SERVICE-BUS-QUEUE")
    payload: dict[str, object] = {
        "event": EVENT_NAME,
        "status": "success",
        "uploaded_count": uploaded_count,
        "days_lookback": days_lookback,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "table_name": table_name,
        "run_id": run_id or str(uuid4()),
    }
    message = ServiceBusMessage(
        body=json.dumps(payload),
        content_type="application/json",
        subject=EVENT_NAME,
    )
    with ServiceBusClient(fully_qualified_namespace=namespace, credential=DefaultAzureCredential()) as client:
        with client.get_queue_sender(queue_name=queue_name) as sender:
            sender.send_messages(message)
    return payload
