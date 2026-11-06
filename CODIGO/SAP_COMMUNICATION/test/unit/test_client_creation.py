"""Pruebas de la factory de clientes.

Ejecutar desde SAP_COMMUNICATION: `python -m unittest test.test_client_creation -v`
Verifica tablas existentes y secretos de Graph.
"""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from shared.client_creation import create_api_clients, create_service_bus_clients


class ClientCreationTests(unittest.TestCase):
    @patch("shared.client_creation.GraphDriveClient")
    @patch("shared.client_creation.AuthGraphClient")
    @patch("shared.client_creation.TableStorageClient")
    @patch("shared.client_creation.KeyVaultClient")
    @patch("shared.client_creation.load_app_config")
    def test_creates_api_clients_and_reads_graph_secrets(
        self, load_config, key_vault, table_client, auth_client, drive_client
    ):
        config = SimpleNamespace(
            storage=SimpleNamespace(
                account_name="storageaccount",
                table_invoices_mail="mailinvoices",
                table_unique_invoices_mail="uniquemailinvoices",
                table_healthcheck_errors="healthcheckerrors",
                table_invoices_arca="arca",
            ),
            key_vault=SimpleNamespace(key_vault_url="https://vault.vault.azure.net"),
            api_auth=SimpleNamespace(username="api-user", password="api-password"),
        )
        load_config.return_value = config
        vault = key_vault.return_value
        vault.get_secret.side_effect = {"TENANT-ID": "tenant", "CLIENT-ID": "client", "CLIENT-SECRET": "secret"}.get

        create_api_clients.cache_clear()
        clients = create_api_clients()

        self.assertIsNotNone(clients)
        self.assertEqual(vault.get_secret.call_count, 3)
        self.assertEqual(table_client.call_count, 3)

    @patch("shared.client_creation.TableStorageClient")
    @patch("shared.client_creation.CpiClient")
    @patch("shared.client_creation.KeyVaultClient")
    @patch("shared.client_creation.load_app_config")
    def test_creates_service_bus_clients_without_key_vault(
        self, load_config, key_vault, cpi_client, table_client
    ):
        load_config.return_value = SimpleNamespace(
            storage=SimpleNamespace(
                account_name="storageaccount",
                table_invoices_mail="mailinvoices",
                table_invoices_arca="arcainvoices",
            ),
            service_bus=SimpleNamespace(arca_batch_size=10),
            cpi=SimpleNamespace(
                endpoint_arca="https://sap.example.com/arca",
                endpoint_mail="https://sap.example.com/mail",
                sap_credential_client_id="client-id",
                sap_credential_client_secret="client-secret",
            ),
        )

        create_service_bus_clients.cache_clear()
        clients = create_service_bus_clients()

        self.assertIsNotNone(clients)
        self.assertEqual(table_client.call_count, 2)
        cpi_client.assert_called_once()
        key_vault.assert_not_called()
        self.assertEqual(clients.arca_batch_size, 10)


if __name__ == "__main__":
    unittest.main()
