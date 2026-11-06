'''
python -m test.test_table_storage_manual
'''
import os

from dotenv import load_dotenv

from shared.table_storage import TableStorageClient, TableStorageConfig


def build_client(table_name_env: str) -> TableStorageClient:
    table_name = os.getenv(table_name_env)
    if not table_name:
        raise EnvironmentError(
            f"Missing environment variable: {table_name_env}"
        )

    account_name = os.getenv("STORAGE_ACCOUNT_NAME")
    if not account_name:
        raise EnvironmentError(
            "Missing environment variable: STORAGE_ACCOUNT_NAME"
        )

    config_table_storage = TableStorageConfig(
        table_name=table_name,
        account_name=account_name,
    )
    return TableStorageClient(config_table_storage)


if __name__ == "__main__":
    load_dotenv()

    arca_client = build_client("TABLE_ARCA_INVOICES")

    # Para pedir valores de la tabla en estado PENDIENTE_SAP.
    staged_invoices = arca_client.get_invoices_pendiente()
    print(len(staged_invoices))
    print(staged_invoices[0])

    # Ajusta estos valores manualmente para probar una actualizacion real.
    # update_result = arca_client.update_arca_entity(
    #     partition_key="20260303",
    #     row_key="01SQJ3NSXCFZ7QFFF7JJFKCAR3GBU6KZSH",
    # )
    # print(update_result or "Estado actualizado correctamente")
