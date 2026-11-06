import os
from dotenv import load_dotenv
from shared.key_vault import KeyVaultClient

def main():
    try:
        load_dotenv()

        client_key_vault = KeyVaultClient(vault_url=os.getenv("KEY_VAULT_URL"))
        user = client_key_vault.get_secret("API-USER")

        print(f"Secreto obtenido: {user}")

    except Exception as e:
        print("Error buscando keyvault: ", e)


if __name__ == "__main__":
    main()

# Para ejecución en local: python -m test.test_key_vault_manual