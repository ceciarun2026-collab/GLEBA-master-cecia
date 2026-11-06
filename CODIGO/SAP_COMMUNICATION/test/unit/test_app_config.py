"""Pruebas de configuración y secretos CPI de Key Vault.

Ejecutar desde SAP_COMMUNICATION:
`python -m unittest discover -s test/unit -p "test_app_config.py" -v`
"""

import os
import unittest
from unittest.mock import patch

from shared.app_config import load_app_config


class AppConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = {
            "KEY_VAULT_URL": "https://vault.vault.azure.net/",
            "STORAGE_ACCOUNT_NAME": "storageaccount",
            "TABLE_INVOICES": "mailinvoices",
            "TABLE_ARCA_INVOICES": "arcainvoices",
            "TABLE_UNIQUE_INVOICES": "uniquemailinvoices",
            "TABLE_HEALTHCHECK_ERRORS": "healthcheckerrors",
            "POST_INVOICES_SERVICE_BUS__fullyQualifiedNamespace": "namespace.servicebus.windows.net",
            "ARCA_POST_INVOICES_QUEUE": "arcainvoices",
            "MAIL_POST_INVOICES_QUEUE": "mailinvoices",
            "ARCA_POST_INVOICES_BATCH_SIZE": "7",
            "SAP_ENDPOINT_ARCA": "https://sap.example.com/arca",
            "SAP_ENDPOINT_MAIL": "https://sap.example.com/mail",
        }

    @patch("shared.app_config.load_dotenv")
    @patch("shared.app_config.KeyVaultClient")
    def test_loads_cpi_secrets_from_key_vault(self, key_vault_class, _):
        secrets = {
            "SAP-CREDENTIAL-CLIENT-ID": "cpi-client-id",
            "SAP-CREDENTIAL-CLIENT-SECRET": "cpi-client-secret",
            "SAP-API-BASIC-USERNAME": "api-user",
            "SAP-API-BASIC-PASSWORD": "api-password",
        }
        key_vault_class.return_value.get_secret.side_effect = secrets.get

        with patch.dict(os.environ, self.environment, clear=True):
            config = load_app_config()

        self.assertEqual(config.cpi.endpoint_arca, self.environment["SAP_ENDPOINT_ARCA"])
        self.assertEqual(config.service_bus.arca_batch_size, 7)
        self.assertEqual(config.cpi.sap_credential_client_id, secrets["SAP-CREDENTIAL-CLIENT-ID"])
        self.assertEqual(
            config.cpi.sap_credential_client_secret,
            secrets["SAP-CREDENTIAL-CLIENT-SECRET"],
        )
        self.assertEqual(config.api_auth.username, "api-user")
        self.assertEqual(config.api_auth.password, "api-password")
        key_vault_class.assert_called_once_with(vault_url=self.environment["KEY_VAULT_URL"])
        self.assertEqual(
            key_vault_class.return_value.get_secret.call_args_list,
            [
                (("SAP-CREDENTIAL-CLIENT-ID",),),
                (("SAP-CREDENTIAL-CLIENT-SECRET",),),
                (("SAP-API-BASIC-USERNAME",),),
                (("SAP-API-BASIC-PASSWORD",),),
            ],
        )

    @patch("shared.app_config.load_dotenv")
    @patch("shared.app_config.KeyVaultClient")
    def test_fails_when_a_cpi_secret_is_missing(self, key_vault_class, _):
        key_vault_class.return_value.get_secret.side_effect = {
            "SAP-CREDENTIAL-CLIENT-ID": "cpi-client-id",
            "SAP-CREDENTIAL-CLIENT-SECRET": "",
        }.get

        with patch.dict(os.environ, self.environment, clear=True):
            with self.assertRaisesRegex(
                EnvironmentError, "Missing Key Vault secret: SAP-CREDENTIAL-CLIENT-SECRET"
            ):
                load_app_config()

    @patch("shared.app_config.load_dotenv")
    @patch("shared.app_config.KeyVaultClient")
    def test_fails_when_arca_batch_size_is_not_positive(self, key_vault_class, _):
        key_vault_class.return_value.get_secret.side_effect = {
            "SAP-CREDENTIAL-CLIENT-ID": "cpi-client-id",
            "SAP-CREDENTIAL-CLIENT-SECRET": "cpi-client-secret",
        }.get

        environment = {**self.environment, "ARCA_POST_INVOICES_BATCH_SIZE": "0"}
        with patch.dict(os.environ, environment, clear=True):
            with self.assertRaisesRegex(ValueError, "entero positivo"):
                load_app_config()


if __name__ == "__main__":
    unittest.main()
