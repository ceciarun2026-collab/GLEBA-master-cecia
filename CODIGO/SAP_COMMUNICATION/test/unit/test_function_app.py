"""Prueba de regresion del montaje Azure Functions -> FastAPI.

Ejecutar desde SAP_COMMUNICATION: `python -m unittest test.test_function_app -v`
Confirma que el HTTP trigger sigue exponiendo el middleware ASGI.
"""

import unittest
from unittest.mock import Mock, patch

import function_app


class FunctionAppTests(unittest.TestCase):
    def test_function_app_is_registered(self):
        functions = function_app.app.get_functions()
        function_names = {item._name for item in functions}
        self.assertTrue({
            "arca_mail_invoices_api",
            "arca_post_invoices_sb_trigger",
            "mail_post_invoices_sb_trigger",
        }.issubset(function_names))

    @patch("function_app.process_post_invoices")
    @patch("function_app.create_service_bus_clients")
    def test_service_bus_dispatches_message_with_selected_source(self, create_clients, process):
        message = Mock()
        message.get_body.return_value = b'{"partition_key":"message","row_key":"invoice"}'

        function_app._process_service_bus_message(message, "mail")

        process.assert_called_once_with(
            source="mail",
            message_payload={"partition_key": "message", "row_key": "invoice"},
            clients=create_clients.return_value,
        )


if __name__ == "__main__":
    unittest.main()
