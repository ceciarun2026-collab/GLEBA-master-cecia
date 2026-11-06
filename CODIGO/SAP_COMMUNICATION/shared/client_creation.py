"""Factory centralizada de clientes utilizados por la API SAP."""

from dataclasses import dataclass
from functools import lru_cache

from shared.app_config import load_app_config
from shared.auth_graph import AuthGraphClient, AuthGraphConfig
from shared.cpi_client import CpiClient, CpiClientConfig
from shared.graph_drive import GraphDriveClient
from shared.key_vault import KeyVaultClient
from shared.table_storage import TableStorageClient, TableStorageConfig


@dataclass(frozen=True, kw_only=True)
class ApiClients:
    table_invoices_mail: TableStorageClient
    table_unique_invoices_mail: TableStorageClient
    healthcheck_errors: TableStorageClient
    auth_graph: AuthGraphClient
    graph_drive: GraphDriveClient
    api_auth_username: str
    api_auth_password: str


@dataclass(frozen=True, kw_only=True)
class ServiceBusClients:
    table_invoices_mail: TableStorageClient
    table_invoices_arca: TableStorageClient
    cpi: CpiClient
    arca_batch_size: int


def _create_table_client(account_name: str, table_name: str) -> TableStorageClient:
    return TableStorageClient(TableStorageConfig(
        table_name=table_name,
        account_name=account_name,
    ))


@lru_cache(maxsize=1)
def create_api_clients() -> ApiClients:
    config = load_app_config()
    key_vault = KeyVaultClient(vault_url=config.key_vault.key_vault_url)
    account_name = config.storage.account_name

    return ApiClients(
        table_invoices_mail=_create_table_client(account_name, config.storage.table_invoices_mail),
        table_unique_invoices_mail=_create_table_client(
            account_name, config.storage.table_unique_invoices_mail
        ),
        healthcheck_errors=_create_table_client(
            account_name, config.storage.table_healthcheck_errors
        ),
        auth_graph=AuthGraphClient(AuthGraphConfig(
            tenant_id=key_vault.get_secret("TENANT-ID"),
            client_id=key_vault.get_secret("CLIENT-ID"),
            client_secret=key_vault.get_secret("CLIENT-SECRET"),
        )),
        graph_drive=GraphDriveClient(),
        api_auth_username=config.api_auth.username,
        api_auth_password=config.api_auth.password,
    )


@lru_cache(maxsize=1)
def create_service_bus_clients() -> ServiceBusClients:
    config = load_app_config()
    account_name = config.storage.account_name
    return ServiceBusClients(
        table_invoices_mail=_create_table_client(account_name, config.storage.table_invoices_mail),
        table_invoices_arca=_create_table_client(account_name, config.storage.table_invoices_arca),
        cpi=CpiClient(CpiClientConfig(
            endpoint_arca=config.cpi.endpoint_arca,
            endpoint_mail=config.cpi.endpoint_mail,
            client_id=config.cpi.sap_credential_client_id,
            client_secret=config.cpi.sap_credential_client_secret,
        )),
        arca_batch_size=config.service_bus.arca_batch_size,
    )
