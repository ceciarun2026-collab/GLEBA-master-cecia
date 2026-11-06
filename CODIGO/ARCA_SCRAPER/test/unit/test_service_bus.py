import json
import os
import unittest
from unittest.mock import patch

from app.service_bus import EVENT_NAME, publish_entities_uploaded


class ServiceBusPublisherTests(unittest.TestCase):
    @patch.dict(os.environ, {
        "SERVICE-BUS-NAMESPACE": "arca.servicebus.windows.net",
        "SERVICE-BUS-QUEUE": "arca-events",
    }, clear=False)
    @patch("app.service_bus.DefaultAzureCredential")
    @patch("app.service_bus.ServiceBusClient")
    def test_publishes_summary_message(self, service_bus_client, credential):
        client = service_bus_client.return_value.__enter__.return_value
        sender = client.get_queue_sender.return_value.__enter__.return_value

        payload = publish_entities_uploaded(
            uploaded_count=4,
            days_lookback=10,
            table_name="arcainvoices",
            run_id="run-123",
        )

        credential.assert_called_once_with()
        service_bus_client.assert_called_once_with(
            fully_qualified_namespace="arca.servicebus.windows.net",
            credential=credential.return_value,
        )
        client.get_queue_sender.assert_called_once_with(queue_name="arca-events")
        sender.send_messages.assert_called_once()
        message = sender.send_messages.call_args.args[0]

        self.assertEqual(payload["event"], EVENT_NAME)
        self.assertEqual(payload["uploaded_count"], 4)
        self.assertEqual(payload["run_id"], "run-123")
        self.assertEqual(message.content_type, "application/json")
        self.assertEqual(message.subject, EVENT_NAME)
        body = b"".join(message.body).decode("utf-8")
        self.assertEqual(json.loads(body), payload)


if __name__ == "__main__":
    unittest.main()
