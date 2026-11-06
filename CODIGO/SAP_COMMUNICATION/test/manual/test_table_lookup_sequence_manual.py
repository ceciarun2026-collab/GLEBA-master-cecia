"""Prueba manual de la secuencia uniquemailinvoices -> mailinvoices.

Ejecutar desde SAP_COMMUNICATION:
`python test/manual/test_table_lookup_sequence_manual.py "30709389552-000500029065"`

Consulta ``uniquemailinvoices`` con ``PartitionKey=FACTURA`` y el
``unique_invoice_id`` como RowKey. Luego consulta ``mailinvoices`` usando
``message_id`` como PartitionKey e ``invoice_id`` como RowKey. No modifica
entidades.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.client_creation import create_api_clients


def main() -> None:
    parser = argparse.ArgumentParser(description="Consulta la relacion de una factura")
    parser.add_argument("unique_invoice_id", help="RowKey de uniquemailinvoices")
    args = parser.parse_args()

    unique_invoice_id = args.unique_invoice_id.strip()
    if not unique_invoice_id:
        parser.error("unique_invoice_id no puede estar vacio")

    clients = create_api_clients()
    unique_entity = clients.table_unique_invoices_mail.get_entity("FACTURA", unique_invoice_id)
    if unique_entity is None:
        raise RuntimeError(
            f"No se encontro la entidad en uniquemailinvoices: {unique_invoice_id}"
        )

    invoice_id = unique_entity.get("invoice_id")
    message_id = unique_entity.get("message_id")
    if not invoice_id or not message_id:
        raise RuntimeError(
            "La entidad de uniquemailinvoices no contiene invoice_id o message_id"
        )

    invoice_entity = clients.table_invoices_mail.get_entity(message_id, invoice_id)
    if invoice_entity is None:
        raise RuntimeError(
            "No se encontro la entidad en mailinvoices: "
            f"PartitionKey={message_id}, RowKey={invoice_id}"
        )

    print(json.dumps({
        "unique_invoice_id": unique_invoice_id,
        "unique_entity": unique_entity,
        "mailinvoices_keys": {"PartitionKey": message_id, "RowKey": invoice_id},
        "mailinvoices_entity": invoice_entity,
    }, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
