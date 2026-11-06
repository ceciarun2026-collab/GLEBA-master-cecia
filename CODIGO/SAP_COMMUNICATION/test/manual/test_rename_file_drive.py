"""Prueba manual del renombre de un archivo en OneDrive mediante Graph.

Ejecutar desde SAP_COMMUNICATION:
`python test/manual/test_rename_file_drive.py "https://runbssms-my.sharepoint.com/personal/john_quintero_runbss_com/Documents/AGENTE%20IA%20FACTURAS%20PROVEEDORES/2026/03/30709389552-000500029065.pdf" 123456`

La prueba obtiene el token de Graph desde Key Vault y renombra realmente el
archivo indicado. No actualiza Table Storage.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.client_creation import create_api_clients


def main() -> None:
    parser = argparse.ArgumentParser(description="Renombra un archivo de OneDrive")
    parser.add_argument("one_drive_url", help="URL de uso compartido del archivo")
    parser.add_argument("numero_contable_sap", help="Nuevo nombre, solo digitos")
    args = parser.parse_args()

    clients = create_api_clients()
    result = clients.graph_drive.rename_file_from_url(
        access_token=clients.auth_graph.get_access_token(),
        one_drive_url=args.one_drive_url,
        new_base_name=args.numero_contable_sap.strip(),
    )
    print(json.dumps({
        "id": result.get("id"),
        "name": result.get("name"),
        "webUrl": result.get("webUrl"),
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
