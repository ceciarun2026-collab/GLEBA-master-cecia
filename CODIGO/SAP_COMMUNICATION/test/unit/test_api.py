"""Pruebas unitarias del endpoint SAP.

Ejecutar desde SAP_COMMUNICATION: `python -m unittest test.test_api -v`
Prueba el flujo exitoso, la idempotencia, validaciones, estados y errores Graph.
"""

import unittest
from base64 import b64encode
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from shared.functions.api import fastapi_app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.clients = MagicMock()
        self.clients.api_auth_username = "api-user"
        self.clients.api_auth_password = "api-password"
        self.clients.table_unique_invoices_mail.get_entity.return_value = {
            "invoice_id": "invoice-1", "message_id": "message-1"
        }
        self.clients.table_invoices_mail.get_entity.return_value = {
            "status": "PENDIENTE_SAP", "one_drive_url": "https://share/file.pdf"
        }
        self.clients.auth_graph.get_access_token.return_value = "token"
        self.clients.graph_drive.rename_file_from_url.return_value = {"webUrl": "https://new/file.pdf"}
        self.clients.table_invoices_mail.update_entity.return_value = {
            "status": "PROCESADO", "numero_contable_sap": "00123",
            "one_drive_url": "https://new/file.pdf"
        }
        credentials = b64encode(b"api-user:api-password").decode()
        self.client = TestClient(fastapi_app, headers={"Authorization": f"Basic {credentials}"})

    @patch("shared.functions.api.create_api_clients")
    def test_missing_basic_auth_returns_401(self, factory):
        factory.return_value.api_auth_username = "api-user"
        factory.return_value.api_auth_password = "api-password"
        client = TestClient(fastapi_app)
        response = client.post("/api/renombrar-factura", json={
            "unique_invoice_id": "id-1", "numero_contable_sap": "00123"
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.headers["www-authenticate"], "Basic")

    @patch("shared.functions.api.create_api_clients")
    def test_success_updates_mailinvoices_after_graph(self, factory):
        factory.return_value = self.clients
        response = self.client.post("/api/renombrar-factura", json={
            "unique_invoice_id": " id-1 ", "numero_contable_sap": "00123"
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["idempotent"])
        self.clients.table_invoices_mail.update_entity.assert_called_once()

    @patch("shared.functions.api.create_api_clients")
    def test_invalid_sap_number_returns_422(self, factory):
        response = self.client.post("/api/renombrar-factura", json={
            "unique_invoice_id": "id-1", "numero_contable_sap": "12A"
        })
        self.assertEqual(response.status_code, 422)
        factory.assert_not_called()

    @patch("shared.functions.api.create_api_clients")
    def test_processed_same_number_is_idempotent(self, factory):
        self.clients.table_invoices_mail.get_entity.return_value = {
            "status": "PROCESADO", "numero_contable_sap": "00123", "one_drive_url": "url"
        }
        factory.return_value = self.clients
        response = self.client.post("/api/renombrar-factura", json={
            "unique_invoice_id": "id-1", "numero_contable_sap": "00123"
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["idempotent"])
        self.clients.graph_drive.rename_file_from_url.assert_not_called()

    @patch("shared.functions.api.create_api_clients")
    def test_graph_failure_does_not_update_table(self, factory):
        factory.return_value = self.clients
        self.clients.graph_drive.rename_file_from_url.side_effect = RuntimeError("Graph down")
        response = self.client.post("/api/renombrar-factura", json={
            "unique_invoice_id": "id-1", "numero_contable_sap": "00123"
        })
        self.assertEqual(response.status_code, 500)
        self.clients.table_invoices_mail.update_entity.assert_not_called()

    @patch("shared.functions.api.create_api_clients")
    def test_missing_unique_invoice_returns_404(self, factory):
        factory.return_value = self.clients
        self.clients.table_unique_invoices_mail.get_entity.return_value = None
        response = self.client.post("/api/renombrar-factura", json={
            "unique_invoice_id": "missing", "numero_contable_sap": "00123"
        })
        self.assertEqual(response.status_code, 404)

    @patch("shared.functions.api.create_api_clients")
    def test_non_pending_status_returns_409(self, factory):
        factory.return_value = self.clients
        self.clients.table_invoices_mail.get_entity.return_value = {
            "status": "EN_PROCESO", "one_drive_url": "url"
        }
        response = self.client.post("/api/renombrar-factura", json={
            "unique_invoice_id": "id-1", "numero_contable_sap": "00123"
        })
        self.assertEqual(response.status_code, 409)
        self.clients.graph_drive.rename_file_from_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
