import os
from dotenv import load_dotenv
from dataclasses import dataclass
from shared.key_vault import KeyVaultClient


@dataclass(frozen=True)
class TableStorageSettings: 
    account_name            : str
    table_invoices_mail : str
    table_invoices_arca : str
    table_unique_invoices_mail : str
    table_healthcheck_errors : str


@dataclass(frozen=True)
class KeyVaultSettings: 
    key_vault_url : str


@dataclass(frozen=True)
class ServiceBusSettings:
    fully_qualified_namespace: str
    arca_post_invoices_queue: str
    mail_post_invoices_queue: str
    arca_batch_size: int


@dataclass(frozen=True)
class CpiSettings:
    endpoint_arca: str
    endpoint_mail: str
    sap_credential_client_secret: str
    sap_credential_client_id: str


@dataclass(frozen=True)
class ApiAuthSettings:
    username: str
    password: str


@dataclass(frozen=True)
class AppConfig: 
    storage : TableStorageSettings
    key_vault : KeyVaultSettings
    service_bus: ServiceBusSettings
    cpi: CpiSettings
    api_auth: ApiAuthSettings

def get_env_var(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if not value:
        raise EnvironmentError(f"Missing environment variable: {name}")
    return value


def _get_positive_int_env_var(name: str, default: str) -> int:
    value = get_env_var(name, default)
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} debe ser un entero positivo") from exc
    if parsed <= 0:
        raise ValueError(f"{name} debe ser un entero positivo")
    return parsed


def _load_keyvault_secrets(secret_names: tuple[str, ...]) -> dict[str, str]:
    vault_url = os.getenv("KEY_VAULT_URL")
    if not vault_url:
        return {}

    client = KeyVaultClient(vault_url=vault_url)
    return {
        name: client.get_secret(name)
        for name in secret_names
    }


def _build_cpi_settings(keyvault_secrets: dict[str, str]) -> CpiSettings:
    def get_secret(name: str) -> str:
        value = keyvault_secrets.get(name)
        if not value:
            raise EnvironmentError(f"Missing Key Vault secret: {name}")
        return value

    return CpiSettings(
        endpoint_arca=get_env_var("SAP_ENDPOINT_ARCA"),
        endpoint_mail=get_env_var("SAP_ENDPOINT_MAIL"),
        sap_credential_client_secret=get_secret("SAP-CREDENTIAL-CLIENT-SECRET"),
        sap_credential_client_id=get_secret("SAP-CREDENTIAL-CLIENT-ID"),
    )


def load_app_config():
    load_dotenv()
    keyvault_secrets = _load_keyvault_secrets(
        (
            "SAP-CREDENTIAL-CLIENT-ID",
            "SAP-CREDENTIAL-CLIENT-SECRET",
            "SAP-API-BASIC-USERNAME",
            "SAP-API-BASIC-PASSWORD",
        )
    )
    return AppConfig(
        storage = TableStorageSettings(
            account_name                = get_env_var("STORAGE_ACCOUNT_NAME"),
            table_invoices_mail         = get_env_var("TABLE_INVOICES"),
            table_invoices_arca         = get_env_var("TABLE_ARCA_INVOICES"),
            table_unique_invoices_mail  = get_env_var("TABLE_UNIQUE_INVOICES"),
            table_healthcheck_errors    = get_env_var("TABLE_HEALTHCHECK_ERRORS")
        ),
        key_vault = KeyVaultSettings(
            key_vault_url = get_env_var("KEY_VAULT_URL")
        ),
        service_bus=ServiceBusSettings(
            fully_qualified_namespace=get_env_var(
                "POST_INVOICES_SERVICE_BUS__fullyQualifiedNamespace"
            ),
            arca_post_invoices_queue=get_env_var("ARCA_POST_INVOICES_QUEUE"),
            mail_post_invoices_queue=get_env_var("MAIL_POST_INVOICES_QUEUE"),
            arca_batch_size=_get_positive_int_env_var(
                "ARCA_POST_INVOICES_BATCH_SIZE", "10"
            ),
        ),
        cpi=_build_cpi_settings(keyvault_secrets),
        api_auth=ApiAuthSettings(
            username=keyvault_secrets["SAP-API-BASIC-USERNAME"],
            password=keyvault_secrets["SAP-API-BASIC-PASSWORD"],
        ),
    )
