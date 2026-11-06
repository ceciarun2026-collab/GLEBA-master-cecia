"""Pruebas unitarias de Table Storage.

Ejecutar desde SAP_COMMUNICATION: `python -m unittest test.test_table_storage -v`
Valida la actualizacion parcial de mailinvoices usando `MERGE`.
"""

import unittest
from unittest.mock import Mock, patch

from azure.data.tables import UpdateMode

from shared.table_storage import TableStorageClient, TableStorageConfig


class TableStorageTests(unittest.TestCase):
    @patch("shared.table_storage.DefaultAzureCredential")
    @patch("shared.table_storage.TableServiceClient")
    def test_update_entity_uses_merge_and_preserves_keys(self, service_class, credential_class):
        table = Mock()
        table.get_entity.return_value = {
            "PartitionKey": "message", "RowKey": "invoice", "status": "PENDIENTE_SAP"
        }
        service_class.return_value.get_table_client.return_value = table
        client = TableStorageClient(TableStorageConfig(
            account_name="storageaccount", table_name="mailinvoices"
        ))

        result = client.update_entity("message", "invoice", {
            "one_drive_url": "new-url", "status": "PROCESADO"
        })

        self.assertEqual(result["one_drive_url"], "new-url")
        kwargs = table.update_entity.call_args.kwargs
        self.assertEqual(kwargs["mode"], UpdateMode.MERGE)
        self.assertEqual(kwargs["entity"]["PartitionKey"], "message")
        self.assertEqual(kwargs["entity"]["RowKey"], "invoice")
        service_class.assert_called_once_with(
            endpoint="https://storageaccount.table.core.windows.net",
            credential=credential_class.return_value,
        )


if __name__ == "__main__":
    unittest.main()
