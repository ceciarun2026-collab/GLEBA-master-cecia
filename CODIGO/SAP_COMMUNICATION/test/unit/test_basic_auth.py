import base64
import unittest
from unittest.mock import MagicMock

from fastapi import HTTPException

from shared.basic_auth import verify_basic_auth


class BasicAuthTests(unittest.TestCase):
    def request(self, value=None):
        request = MagicMock()
        request.headers.get.return_value = value
        return request

    def test_accepts_valid_credentials(self):
        encoded = base64.b64encode(b"api-user:api-password").decode()
        verify_basic_auth(
            self.request(f"Basic {encoded}"), "api-user", "api-password"
        )

    def test_rejects_missing_credentials(self):
        with self.assertRaises(HTTPException) as context:
            verify_basic_auth(self.request(), "api-user", "api-password")
        self.assertEqual(context.exception.status_code, 401)
        self.assertEqual(context.exception.headers["WWW-Authenticate"], "Basic")

    def test_rejects_invalid_credentials(self):
        encoded = base64.b64encode(b"wrong:password").decode()
        with self.assertRaises(HTTPException) as context:
            verify_basic_auth(
                self.request(f"Basic {encoded}"), "api-user", "api-password"
            )
        self.assertEqual(context.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
