"""
python -m test.integration.test_key_vault
"""
import os

from dotenv import load_dotenv

from app.key_vault import KeyVaultClient


def main() -> None:
    load_dotenv()

    vault_url = os.getenv("KEY-VAULT-URL")
    if not vault_url:
        raise RuntimeError("Falta KEY-VAULT-URL para ejecutar la prueba de integracion.")

    key_vault_client = KeyVaultClient(vault_url=vault_url)
    print("ARCA-CUIT")
    print(key_vault_client.get_secret(name="ARCA-CUIT"))


if __name__ == "__main__":
    main()
