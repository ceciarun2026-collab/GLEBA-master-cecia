"""Prueba de integración de acceso a secretos CPI en Azure Key Vault.

Ejecutar desde SAP_COMMUNICATION:
`python test/integration/test_cpi_key_vault.py`

Requiere `KEY_VAULT_URL` y una identidad autenticada con permiso `get` sobre
los secretos. La prueba solo lee los secretos y nunca muestra sus valores.
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.key_vault import KeyVaultClient


CPI_SECRET_NAMES = (
    "SAP-CREDENTIAL-CLIENT-ID",
    "SAP-CREDENTIAL-CLIENT-SECRET",
)


def main() -> None:
    load_dotenv()
    vault_url = os.getenv("KEY_VAULT_URL")
    if not vault_url:
        raise EnvironmentError("Missing environment variable: KEY_VAULT_URL")

    client = KeyVaultClient(vault_url=vault_url)
    for secret_name in CPI_SECRET_NAMES:
        value = client.get_secret(secret_name)
        if not value:
            raise RuntimeError(f"El secreto '{secret_name}' esta vacio")
        print(f"Acceso correcto al secreto: {secret_name}")

    print("Prueba de integración Key Vault finalizada correctamente.")


if __name__ == "__main__":
    main()
