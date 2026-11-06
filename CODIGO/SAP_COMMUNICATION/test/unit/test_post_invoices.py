"""Pruebas del procesamiento de respuestas CPI y estados SAP."""

import json
import unittest
from unittest.mock import MagicMock

from shared.cpi_client import CpiHttpError
from shared.functions.post_invoices import CpiBusinessError, process_post_invoices


class PostInvoicesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clients = MagicMock()
        self.clients.arca_batch_size = 10

    @staticmethod
    def _result(processed=1, omitted=0, errors=0, error_ids=None, omitted_ids=None):
        return {
            "procesados": processed,
            "omitidos": omitted,
            "con_error": errors,
            "errores": error_ids or [],
            "omitidos_ids": omitted_ids or [],
        }

    def test_arca_marks_processed_entities_only(self):
        entities = [
            {"PartitionKey": "20260901", "RowKey": "invoice-1"},
            {"PartitionKey": "20260901", "RowKey": "invoice-2"},
        ]
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = entities
        send = MagicMock(return_value=self._result(processed=2))

        result = process_post_invoices(source="arca", message_payload={}, clients=self.clients, send_payload=send)

        self.assertEqual(result["batches_sent"], 1)
        self.assertEqual(self.clients.table_invoices_arca.update_entity.call_count, 2)
        send.assert_called_once()

    def test_arca_uses_rowkey_as_unique_invoice_id(self):
        entity = {
            "PartitionKey": "20260901",
            "RowKey": "30512823099-00007-00006843",
            "status": "PENDIENTE_SAP",
        }
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = [entity]
        send = MagicMock(return_value=self._result())

        process_post_invoices(
            source="arca", message_payload={}, clients=self.clients, send_payload=send
        )

        payload = send.call_args.args[0]
        self.assertEqual(
            payload["registros"][0]["unique_invoice_id"],
            "30512823099-00007-00006843",
        )

    def test_arca_logs_unique_invoice_ids_being_sent(self):
        entities = [
            {"PartitionKey": "20260901", "RowKey": "invoice-1"},
            {"PartitionKey": "20260901", "RowKey": "invoice-2"},
        ]
        self.clients.arca_batch_size = 10
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = entities
        send = MagicMock(return_value=self._result(processed=2))

        with self.assertLogs("shared.functions.post_invoices", level="INFO") as logs:
            process_post_invoices(source="arca", message_payload={}, clients=self.clients, send_payload=send)

        output = "\n".join(logs.output)
        self.assertIn("unique_invoice_ids=['invoice-1', 'invoice-2']", output)

    def test_arca_partial_response_updates_successes_and_retries_errors(self):
        entities = [
            {"PartitionKey": "20260901", "RowKey": "invoice-1"},
            {"PartitionKey": "20260901", "RowKey": "invoice-2"},
            {"PartitionKey": "20260901", "RowKey": "invoice-3"},
        ]
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = entities
        send = MagicMock(return_value=self._result(
            processed=1,
            omitted=1,
            errors=1,
            error_ids=["invoice-3"],
            omitted_ids=["invoice-2"],
        ))

        with self.assertRaises(CpiBusinessError):
            process_post_invoices(source="arca", message_payload={}, clients=self.clients, send_payload=send)

        self.clients.table_invoices_arca.update_entity.assert_called_once_with(
            partition_key="20260901", row_key="invoice-1", fields={"status": "PROCESADO"}
        )

    def test_arca_technical_failure_falls_back_to_unitary_sends(self):
        entities = [
            {"PartitionKey": "20260901", "RowKey": "invoice-1"},
            {"PartitionKey": "20260901", "RowKey": "invoice-2"},
        ]
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = entities
        send = MagicMock(side_effect=[
            RuntimeError("network"),
            self._result(),
            self._result(),
        ])

        result = process_post_invoices(source="arca", message_payload={}, clients=self.clients, send_payload=send)

        self.assertEqual(result["unitary_fallbacks"], 2)
        self.assertEqual(send.call_count, 3)

    def test_arca_http_failure_does_not_fallback_or_update(self):
        entity = {"PartitionKey": "20260901", "RowKey": "invoice-1"}
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = [entity]
        send = MagicMock(side_effect=CpiHttpError(500, "communication"))

        with self.assertRaises(CpiHttpError):
            process_post_invoices(source="arca", message_payload={}, clients=self.clients, send_payload=send)

        send.assert_called_once()
        self.clients.table_invoices_arca.update_entity.assert_not_called()

    def test_arca_inconsistent_response_does_not_update(self):
        entity = {"PartitionKey": "20260901", "RowKey": "invoice-1"}
        self.clients.table_invoices_arca.get_invoices_pendiente.return_value = [entity]

        with self.assertRaises(ValueError):
            process_post_invoices(
                source="arca",
                message_payload={},
                clients=self.clients,
                send_payload=MagicMock(return_value=self._result(processed=0)),
            )

        self.clients.table_invoices_arca.update_entity.assert_not_called()

    def _mail_payload(self, invoice_id="invoice-1"):
        return {
            "partition_key": "message-1",
            "row_key": invoice_id,
            "Registros": [{
                "unique_invoice_id": invoice_id,
                "status": "PENDIENTE_SAP",
                "contabilizacion_fi": json.dumps({
                    "status": "valido",
                    "campos_extraidos": {},
                    "bases_calculo": {},
                    "posiciones": [{"importe": "100.00"}],
                }),
                "items_factura": "[]",
                "numero_de_factura_secundarios": json.dumps(["0001-00000002"]),
                "numero_de_remito": "[]",
                "subtotal_neto_gravado_iva_2_5": "0.00",
                "subtotal_neto_gravado_iva_5": "0.00",
                "subtotal_neto_gravado_iva_10_5": "0.00",
                "subtotal_neto_gravado_iva_21": "1108045.66",
                "subtotal_neto_gravado_iva_27": "0.00",
                "orden_de_compra": "[]",
                "percepciones": "[]",
                "items_otros_impuestos_o_tributos": "[]",
                "fecha_de_emision": "2026-06-10",
                "divisa_monto_total": "ARS",
                "comentarios_ia": "ok",
            }],
        }

    def test_mail_deserializes_structured_fields_before_cpi(self):
        payload = self._mail_payload()
        send = MagicMock(return_value=self._result())

        result = process_post_invoices(source="mail", message_payload=payload, clients=self.clients, send_payload=send)

        record = result["Registros"][0]
        self.assertIsInstance(record["contabilizacion_fi"], dict)
        self.assertEqual(record["contabilizacion_fi"]["status"], "valido")
        self.assertIsInstance(record["items_factura"], list)
        self.assertIsInstance(record["percepciones"], list)
        self.assertIsInstance(record["numero_de_remito"], list)
        self.assertEqual(record["numero_de_factura_secundarios"], ["0001-00000002"])
        self.assertEqual(record["subtotal_neto_gravado_iva_21"], "1108045.66")
        self.assertEqual(record["subtotal_neto_gravado_iva_2_5"], "0.00")
        self.clients.table_invoices_mail.update_entity.assert_called_once_with(
            partition_key="message-1", row_key="invoice-1", fields={"status": "ENVIADO_SAP"}
        )

    def test_mail_logs_unique_invoice_id_being_sent(self):
        payload = self._mail_payload("mail-invoice-123")
        send = MagicMock(return_value=self._result())

        with self.assertLogs("shared.functions.post_invoices", level="INFO") as logs:
            process_post_invoices(source="mail", message_payload=payload, clients=self.clients, send_payload=send)

        self.assertIn("unique_invoice_id=mail-invoice-123", "\n".join(logs.output))

    def test_mail_invalid_structured_field_does_not_send(self):
        payload = self._mail_payload()
        payload["Registros"][0]["percepciones"] = "not-json"
        send = MagicMock()

        with self.assertRaises(ValueError):
            process_post_invoices(
                source="mail",
                message_payload=payload,
                clients=self.clients,
                send_payload=send,
            )

        send.assert_not_called()
        self.clients.table_invoices_mail.update_entity.assert_not_called()

    def test_mail_omitted_does_not_update(self):
        payload = self._mail_payload()
        send = MagicMock(return_value=self._result(processed=0, omitted=1, omitted_ids=["invoice-1"]))

        process_post_invoices(source="mail", message_payload=payload, clients=self.clients, send_payload=send)

        self.clients.table_invoices_mail.update_entity.assert_not_called()

    def test_mail_error_keeps_pending_and_retries(self):
        payload = self._mail_payload()
        send = MagicMock(return_value=self._result(processed=0, errors=1, error_ids=["invoice-1"]))

        with self.assertRaises(CpiBusinessError):
            process_post_invoices(source="mail", message_payload=payload, clients=self.clients, send_payload=send)

        self.clients.table_invoices_mail.update_entity.assert_not_called()

    def test_mail_http_error_does_not_update(self):
        payload = self._mail_payload()
        send = MagicMock(side_effect=CpiHttpError(400, "authorization"))

        with self.assertRaises(CpiHttpError):
            process_post_invoices(source="mail", message_payload=payload, clients=self.clients, send_payload=send)

        self.clients.table_invoices_mail.update_entity.assert_not_called()

    def test_invalid_mail_payload_does_not_send_or_update(self):
        send = MagicMock()
        with self.assertRaises(ValueError):
            process_post_invoices(
                source="mail",
                message_payload={"partition_key": "message-1"},
                clients=self.clients,
                send_payload=send,
            )
        send.assert_not_called()
        self.clients.table_invoices_mail.update_entity.assert_not_called()


if __name__ == "__main__":
    unittest.main()
