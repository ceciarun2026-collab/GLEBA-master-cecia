"""Pruebas del token app-only de Graph.

Ejecutar desde SAP_COMMUNICATION: `python -m unittest test.test_auth_graph -v`
Valida endpoint, scope y credenciales de client credentials.
"""

import unittest
from unittest.mock import Mock, patch

from shared.auth_graph import AuthGraphClient, AuthGraphConfig


class AuthGraphTests(unittest.TestCase):
    @patch("shared.auth_graph.requests.post")
    def test_requests_app_only_token(self, post):
        response = Mock()
        response.json.return_value = {"access_token": "token"}
        post.return_value = response

        token = AuthGraphClient(AuthGraphConfig(
            tenant_id="tenant", client_id="client", client_secret="secret"
        )).get_access_token()

        self.assertEqual(token, "token")
        post.assert_called_once()
        self.assertIn("tenant/oauth2/v2.0/token", post.call_args.args[0])
        self.assertEqual(post.call_args.kwargs["data"]["scope"], "https://graph.microsoft.com/.default")


if __name__ == "__main__":
    unittest.main()
