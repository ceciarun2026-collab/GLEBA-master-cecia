"""Prueba de integración de Table Storage con Managed Identity.

Ejecutar desde SAP_COMMUNICATION:
`python test/integration/test_table_storage.py --table arca`
`python test/integration/test_table_storage.py --table mail --partition-key MESSAGE --row-key INVOICE`

La prueba usa ``STORAGE_ACCOUNT_NAME`` y ``DefaultAzureCredential``. Por
defecto solo consulta. Para validar también ``MERGE`` se requiere confirmar
explícitamente la escritura:
`python test/integration/test_table_storage.py --table arca --partition-key 20260901 --row-key ID --update-status PROCESADO --confirm-update`
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.table_storage import TableStorageClient, TableStorageConfig


TABLE_ENVIRONMENT_VARIABLES = {
    "arca": "TABLE_ARCA_INVOICES",
    "mail": "TABLE_INVOICES",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Prueba Table Storage con Managed Identity")
    parser.add_argument("--table", choices=TABLE_ENVIRONMENT_VARIABLES, required=True)
    parser.add_argument("--partition-key")
    parser.add_argument("--row-key")
    parser.add_argument(
        "--update-status",
        choices=("PENDIENTE_SAP", "ENVIADO_SAP", "PROCESADO"),
        help="Estado a actualizar mediante MERGE",
    )
    parser.add_argument(
        "--confirm-update",
        action="store_true",
        help="Confirma explícitamente una escritura en Table Storage",
    )
    return parser


def main() -> None:
    load_dotenv()
    args = build_parser().parse_args()

    account_name = os.getenv("STORAGE_ACCOUNT_NAME")
    table_name = os.getenv(TABLE_ENVIRONMENT_VARIABLES[args.table])
    if not account_name:
        raise EnvironmentError("Missing environment variable: STORAGE_ACCOUNT_NAME")
    if not table_name:
        raise EnvironmentError(
            f"Missing environment variable: {TABLE_ENVIRONMENT_VARIABLES[args.table]}"
        )
    if bool(args.partition_key) != bool(args.row_key):
        raise ValueError("partition-key y row-key deben enviarse juntos")
    if args.update_status and not (args.partition_key and args.row_key):
        raise ValueError("Para actualizar se requieren partition-key y row-key")
    if args.update_status and not args.confirm_update:
        raise ValueError("La actualización requiere --confirm-update")

    client = TableStorageClient(TableStorageConfig(
        account_name=account_name,
        table_name=table_name,
    ))

    result = {"table": table_name, "account": account_name, "operation": "read"}
    if args.partition_key:
        entity = client.get_entity(args.partition_key, args.row_key)
        if entity is None:
            raise LookupError(
                f"Entidad no encontrada: PartitionKey={args.partition_key}, RowKey={args.row_key}"
            )
        result["entity"] = entity
        if args.update_status:
            updated = client.update_entity(
                args.partition_key,
                args.row_key,
                {"status": args.update_status},
            )
            result["operation"] = "read_and_merge_update"
            result["updated_entity"] = updated
    else:
        entities = client.get_invoices_pendiente()
        result["operation"] = "query_pending"
        result["pending_count"] = len(entities)
        result["entities"] = entities

    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
