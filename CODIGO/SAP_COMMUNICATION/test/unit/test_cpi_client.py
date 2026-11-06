"""Pruebas del cliente HTTP de SAP CPI."""

import unittest
from unittest.mock import Mock, patch

import requests

from shared.cpi_client import CpiClient, CpiClientConfig, CpiHttpError, CpiResponseError


class CpiClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = CpiClientConfig(
            endpoint_arca="https://sap.example.com/arca",
            endpoint_mail="https://sap.example.com/mail",
            client_id="client-id",
            client_secret="client-secret",
        )

    @staticmethod
    def _success_response() -> dict:
        return {
            "procesados": 1,
            "omitidos": 0,
            "con_error": 0,
            "errores": [],
            "omitidos_ids": [],
        }

    @patch("shared.cpi_client.requests.post")
    def test_sends_arca_records_using_basic_auth(self, post):
        response = Mock()
        response.json.return_value = self._success_response()
        post.return_value = response
        payload = {"registros": [{"fecha_de_emision": "2026-05-03"}]}

        result = CpiClient(self.config).send_arca_records(payload)

        post.assert_called_once_with(
            "https://sap.example.com/arca",
            json=payload,
            auth=("client-id", "client-secret"),
            headers={"Content-Type": "application/json"},
            timeout=30,
            verify=True,
        )
        response.raise_for_status.assert_called_once()
        self.assertEqual(result, self._success_response())

    @patch("shared.cpi_client.requests.post")
    def test_sends_mail_records_to_mail_endpoint_using_basic_auth(self, post):
        response = Mock()
        response.json.return_value = self._success_response()
        post.return_value = response
        payload = {"Registros": [{"unique_invoice_id": "invoice-1"}]}

        CpiClient(self.config).send_mail_records(payload)

        post.assert_called_once_with(
            "https://sap.example.com/mail",
            json=payload,
            auth=("client-id", "client-secret"),
            headers={"Content-Type": "application/json"},
            timeout=30,
            verify=True,
        )

    @patch("shared.cpi_client.requests.post")
    def test_raises_typed_error_for_http_500(self, post):
        response = Mock(status_code=500)
        response.raise_for_status.side_effect = requests.HTTPError("CPI unavailable")
        post.return_value = response

        with self.assertRaises(CpiHttpError) as context:
            CpiClient(self.config).send_arca_records({"registros": []})

        self.assertEqual(context.exception.status_code, 500)

    @patch("shared.cpi_client.requests.post")
    def test_raises_typed_error_for_http_400(self, post):
        response = Mock(status_code=400)
        response.raise_for_status.side_effect = requests.HTTPError("unauthorized")
        post.return_value = response

        with self.assertRaises(CpiHttpError) as context:
            CpiClient(self.config).send_mail_records({"Registros": []})

        self.assertEqual(context.exception.status_code, 400)

    @patch("shared.cpi_client.requests.post")
    def test_rejects_invalid_json_response(self, post):
        response = Mock()
        response.json.side_effect = ValueError("invalid json")
        post.return_value = response

        with self.assertRaises(CpiResponseError):
            CpiClient(self.config).send_arca_records({"registros": []})

    @patch("shared.cpi_client.requests.post")
    def test_rejects_invalid_response_contract(self, post):
        response = Mock()
        response.json.return_value = {
            "procesados": "1",
            "omitidos": 0,
            "con_error": 0,
            "errores": [],
            "omitidos_ids": [],
        }
        post.return_value = response

        with self.assertRaises(CpiResponseError):
            CpiClient(self.config).send_arca_records({"registros": []})

    def test_requires_https_endpoint(self):
        with self.assertRaisesRegex(ValueError, "debe usar HTTPS"):
            CpiClient(CpiClientConfig(
                endpoint_arca="http://sap.example.com/arca",
                endpoint_mail="https://sap.example.com/mail",
                client_id="client-id",
                client_secret="client-secret",
            ))


if __name__ == "__main__":
    unittest.main()
