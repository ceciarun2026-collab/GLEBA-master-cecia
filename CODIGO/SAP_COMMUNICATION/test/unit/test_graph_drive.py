"""Pruebas unitarias del cliente Graph Drive.

Ejecutar desde SAP_COMMUNICATION: `python -m unittest test.test_graph_drive -v`
Valida la codificacion de enlaces, la extension, el PATCH y la idempotencia.
"""

import base64
import unittest
from unittest.mock import Mock, patch

from shared.graph_drive import GraphDriveClient


class GraphDriveTests(unittest.TestCase):
    def test_encode_sharing_url_uses_graph_u_token(self):
        url = "https://contoso.sharepoint.com/:u:/s/invoices/AbC?e=x"
        expected = base64.b64encode(url.encode()).decode().rstrip("=").replace("/", "_").replace("+", "-")
        self.assertEqual(GraphDriveClient.encode_sharing_url(url), "u!" + expected)

    @patch("shared.graph_drive.requests.patch")
    @patch("shared.graph_drive.requests.get")
    def test_renames_preserving_extension(self, get, patch_request):
        get.return_value = Mock(status_code=200, json=lambda: {
            "id": "item", "name": "factura.pdf", "file": {"mimeType": "application/pdf"},
            "parentReference": {"driveId": "drive"}, "webUrl": "old",
        })
        patch_request.return_value = Mock(status_code=200, json=lambda: {"name": "123.pdf", "webUrl": "new"})

        result = GraphDriveClient().rename_file_from_url(
            access_token="token", one_drive_url="https://share", new_base_name="123"
        )

        self.assertEqual(result["webUrl"], "new")
        self.assertEqual(patch_request.call_args.kwargs["json"], {"name": "123.pdf"})

    @patch("shared.graph_drive.requests.patch")
    @patch("shared.graph_drive.requests.get")
    def test_does_not_patch_already_renamed_file(self, get, patch_request):
        get.return_value = Mock(status_code=200, json=lambda: {
            "id": "item", "name": "123.xml", "file": {"mimeType": "application/xml"},
            "parentReference": {"driveId": "drive"}, "webUrl": "current",
        })
        result = GraphDriveClient().rename_file_from_url(
            access_token="token", one_drive_url="https://share", new_base_name="123"
        )
        self.assertEqual(result["webUrl"], "current")
        patch_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
