import logging
from html import unescape
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from azure.core.exceptions import HttpResponseError, ResourceExistsError
from azure.data.tables import TableServiceClient
from azure.identity import DefaultAzureCredential

from arca_scraper.config import get_required_env
from arca_scraper.data_pipeline import (
    dataframe_to_entities,
    dedupe_entities,
    load_csv_dataframe,
    replace_column_values,
)

logger = logging.getLogger(__name__)

_BATCH_SIZE = 100


def load_storage_settings(table_env_name: str) -> tuple[str, str]:
    account_name = get_required_env("STORAGE-ACCOUNT-NAME")
    table_name = get_required_env(table_env_name)
    return account_name, table_name


def _create_table_service(account_name: str) -> TableServiceClient:
    endpoint = f"https://{account_name}.table.core.windows.net"
    return TableServiceClient(
        endpoint=endpoint,
        credential=DefaultAzureCredential(),
    )


def _build_partition_range(days_lookback: int) -> tuple[str, str]:
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=days_lookback)
    return start_date.strftime("%Y%m%d"), today.strftime("%Y%m%d")


def _load_existing_keys(table_client, start_partition: str, end_partition: str) -> set[tuple[str, str]]:
    filter_query = f"PartitionKey ge '{start_partition}' and PartitionKey le '{end_partition}'"
    entities = table_client.query_entities(
        query_filter=filter_query,
        select=["PartitionKey", "RowKey"],
    )
    return {
        (entity["PartitionKey"], entity["RowKey"])
        for entity in entities
        if "PartitionKey" in entity and "RowKey" in entity
    }


def _chunked(items: list[dict[str, str]], size: int):
    for index in range(0, len(items), size):
        yield list(items[index:index + size])


def _log_upload_progress(processed: int, total: int, milestones: set[int]) -> None:
    if total <= 0:
        return

    for milestone in (25, 50, 75, 100):
        if milestone in milestones:
            continue
        threshold = (total * milestone + 99) // 100
        if processed >= threshold:
            logger.info(
                "Table Storage: subida procesada al %d%% (%d/%d entidades).",
                milestone,
                min(processed, total),
                total,
            )
            milestones.add(milestone)


def _submit_chunk(table_client, partition_key: str, chunk: list[dict[str, str]]) -> None:
    operations = [("create", entity) for entity in chunk]
    try:
        table_client.submit_transaction(operations)
    except ResourceExistsError:
        logger.warning(
            "Lote duplicado omitido para PartitionKey=%s (%d entidades).",
            partition_key,
            len(chunk),
        )
        raise


def _submit_chunk_one_by_one(table_client, partition_key: str, chunk: list[dict[str, str]]) -> tuple[int, int, int]:
    uploaded = 0
    duplicated = 0
    failed = 0

    for entity in chunk:
        try:
            table_client.create_entity(entity=entity)
            uploaded += 1
        except ResourceExistsError:
            duplicated += 1
            logger.warning(
                "Entidad duplicada omitida: PartitionKey=%s RowKey=%s",
                partition_key,
                entity["RowKey"],
            )
        except HttpResponseError as exc:
            failed += 1
            logger.error(
                "Error subiendo entidad PartitionKey=%s RowKey=%s: %s",
                partition_key,
                entity["RowKey"],
                exc.message or str(exc),
            )
        except Exception as exc:
            failed += 1
            logger.error(
                "Error inesperado subiendo entidad PartitionKey=%s RowKey=%s: %s",
                partition_key,
                entity["RowKey"],
                exc,
            )

    return uploaded, duplicated, failed


def _upload_entities_in_batches(table_client, entities: list[dict[str, str]]) -> tuple[int, int, int]:
    uploaded = 0
    duplicated = 0
    failed = 0
    processed = 0
    progress_milestones: set[int] = set()

    entities_by_partition: dict[str, list[dict[str, str]]] = {}
    for entity in entities:
        entities_by_partition.setdefault(entity["PartitionKey"], []).append(entity)

    total_entities = len(entities)
    for partition_key, partition_entities in sorted(entities_by_partition.items()):
        for chunk in _chunked(partition_entities, _BATCH_SIZE):
            try:
                _submit_chunk(table_client, partition_key, chunk)
                uploaded += len(chunk)
            except ResourceExistsError:
                duplicated += len(chunk)
            except HttpResponseError:
                logger.warning(
                    "Fallo el lote completo PartitionKey=%s; se reintentara entidad por entidad",
                    partition_key,
                )
                chunk_uploaded, chunk_duplicated, chunk_failed = _submit_chunk_one_by_one(
                    table_client,
                    partition_key,
                    chunk,
                )
                uploaded += chunk_uploaded
                duplicated += chunk_duplicated
                failed += chunk_failed

            processed += len(chunk)
            _log_upload_progress(processed, total_entities, progress_milestones)

    return uploaded, duplicated, failed


def load_arca_money_codes() -> dict[str, str]:
    account_name, table_name = load_storage_settings(table_env_name="TABLE-ARCA-MONEY-CODES")
    service = _create_table_service(account_name)
    table_client = service.create_table_if_not_exists(table_name=table_name)
    entities = table_client.query_entities(
        query_filter="PartitionKey eq 'ARCA_MONEY_CODE'",
        select=["RowKey", "codigo_arca"],
    )
    money_codes: dict[str, str] = {}
    for entity in entities:
        row_key = str(entity.get("RowKey", "")).strip()
        code = str(entity.get("codigo_arca", "")).strip()
        if not code or not row_key:
            continue

        money_codes[code] = row_key

    return money_codes


def _apply_money_code_mapping(dataframe):
    money_codes = load_arca_money_codes()
    if not money_codes:
        logger.warning("No se encontraron codigos de moneda en TABLE-ARCA-MONEY-CODES.")
        return dataframe

    mapped_dataframe = replace_column_values(dataframe, "moneda", money_codes)
    unmapped_values = sorted(
        {
            str(value).strip()
            for value in mapped_dataframe.get("moneda", [])
            if str(value).strip() and str(value).strip() not in set(money_codes.values())
        }
    )
    if unmapped_values:
        logger.warning("Monedas sin correspondencia parametrizada: %s", ", ".join(unmapped_values))
    return mapped_dataframe


def upload_csv_to_table(
    csv_path: str,
    days_lookback: int = 10,
) -> int:
    account_name, table_name = load_storage_settings(table_env_name="TABLE-ARCA-INVOICES")

    dataframe = load_csv_dataframe(csv_path)
    if dataframe.empty:
        logger.warning("El CSV %s no contiene filas para subir.", csv_path)
        return 0

    dataframe = _apply_money_code_mapping(dataframe)

    service = _create_table_service(account_name)
    table_client = service.create_table_if_not_exists(table_name=table_name)

    csv_entities = dedupe_entities(dataframe_to_entities(dataframe))
    if not csv_entities:
        logger.warning("El CSV %s no produjo entidades validas para subir.", csv_path)
        return 0

    start_partition, end_partition = _build_partition_range(days_lookback)
    existing_keys = _load_existing_keys(table_client, start_partition, end_partition)
    new_entities = [
        entity for entity in csv_entities
        if (entity["PartitionKey"], entity["RowKey"]) not in existing_keys
    ]

    logger.info(
        "Table Storage: %d entidades en CSV, %d existentes entre %s y %s, %d nuevas por subir.",
        len(csv_entities),
        len(existing_keys),
        start_partition,
        end_partition,
        len(new_entities),
    )

    if not new_entities:
        logger.info("No hay entidades nuevas para subir a la tabla '%s'.", table_name)
        return 0

    uploaded, duplicated, failed = _upload_entities_in_batches(table_client, new_entities)
    logger.info(
        "Table Storage: %d nuevas, %d duplicadas, %d con error en la tabla '%s'.",
        uploaded,
        duplicated,
        failed,
        table_name,
    )
    return uploaded


def error_registry_healthcheck(step: str = "unknown", error: Exception | None = None) -> None:
    account_name, table_name = load_storage_settings(table_env_name="TABLE-HEALTHCHECK-ERRORS")
    service = _create_table_service(account_name)
    table_client = service.create_table_if_not_exists(table_name=table_name)
    registry_time = datetime.now(timezone.utc).isoformat()
    partition_key = datetime.now(timezone.utc).strftime("%Y%m%d") 
    entity = {
        "PartitionKey": partition_key,
        "RowKey": f"{registry_time}-{uuid4().hex}",
        "timestamp": registry_time,
        "source": "SCRAPER_ARCA",
        "step": step,
        "error_type": type(error).__name__ if error else "",
        "error_message": str(error) if error else "",
        "is_notified": True
    }
    try:
        table_client.create_entity(entity=entity)
    except ResourceExistsError:
        logger.warning("Entidad de error ya existe en la tabla '%s'.", table_name)
