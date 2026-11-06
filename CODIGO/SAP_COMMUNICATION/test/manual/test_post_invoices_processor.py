"""Prueba manual del procesador post-invoices.

Ejecutar desde SAP_COMMUNICATION:
`python test/manual/test_post_invoices_processor.py arca --execute`
`python test/manual/test_post_invoices_processor.py mail --payload '{"partition_key":"message-id","row_key":"invoice-id","Registros":[{"unique_invoice_id":"invoice-id","status":"PENDIENTE_SAP"}]}' --execute`

Con ``--execute`` envia el payload al endpoint CPI configurado y cambia estados
en Table Storage segun la respuesta de negocio recibida.
Sin esa opcion solo valida el JSON de entrada; no consulta ni modifica Azure.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.client_creation import create_service_bus_clients
from shared.functions.post_invoices import process_post_invoices


def main() -> None:
    parser = argparse.ArgumentParser(description="Procesa un lote post-invoices")
    parser.add_argument("source", choices=("arca", "mail"))
    parser.add_argument("--payload", default="{}", help="Mensaje JSON; requerido funcionalmente para mail")
    parser.add_argument("--execute", action="store_true", help="Confirma la ejecucion contra Azure")
    args = parser.parse_args()
    payload = json.loads(args.payload)

    if not args.execute:
        print(json.dumps({"source": args.source, "message_payload": payload, "execute": False}))
        return

    result = process_post_invoices(
        source=args.source,
        message_payload=payload,
        clients=create_service_bus_clients(),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
