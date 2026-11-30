import os

import requests
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient

vault_url = os.environ["KEY-VAULT-URL"]
key_vault = SecretClient(
    vault_url=vault_url,
    credential=DefaultAzureCredential(),
)

username = key_vault.get_secret("SAP-CALLBACK-USERNAME").value
password = key_vault.get_secret("SAP-CALLBACK-PASSWORD").value

payload = {
    "registros": [
        {
            "mjahr": "2026",
            "mblnr": "5000024370",
            "posicion": "0001",
            "movimiento": False,
            "movementId": "",
            "mensaje": "PRUEBA DE CONECTIVIDAD DESDE AZURE - SIN MOVIMIENTO",
        }
    ]
}

response = requests.post(
    "https://anasac-z8m3yc9u.it-cpi008-rt.cfapps.br10.hana.ondemand.com/http/Azure/Senasa/Scrapper",
    json=payload,
    auth=(username, password),
    timeout=60,
)

print(f"CPI_HTTP_STATUS={response.status_code}", flush=True)
response.raise_for_status()
print("CPI_CALLBACK_ACCEPTED=true", flush=True)