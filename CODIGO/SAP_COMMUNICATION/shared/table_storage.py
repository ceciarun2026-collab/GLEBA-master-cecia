import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.data.tables import TableServiceClient, UpdateMode
from azure.identity import DefaultAzureCredential



@dataclass(frozen=True, kw_only=True)
class TableStorageConfig:
    table_name: str
    account_name: str


class TableStorageClient:
    def __init__(self, config: TableStorageConfig) -> None:
        self._config = config
        try:
            if not self._config.account_name:
                raise ValueError("account_name es obligatorio para Table Storage")
            service_client = TableServiceClient(
                endpoint=(
                    f"https://{self._config.account_name}.table.core.windows.net"
                ),
                credential=DefaultAzureCredential(),
            )
            self._table_client = service_client.get_table_client(
                self._config.table_name
            )
        except Exception as e:
            logging.exception(
                "Error inicializando TableStorageClient",
                extra={"table_name": self._config.table_name},
            )
            raise ValueError(
                f"Configuracion del Table Storage invalida: {str(e)}"
            ) from e

    def get_entity(
        self,
        partition_key: str,
        row_key: str,
    ) -> Optional[Dict[str, Any]]:
        try:
            entity = self._table_client.get_entity(
                partition_key=partition_key,
                row_key=row_key,
            )
            return dict(entity)
        except ResourceNotFoundError:
            return None

    def update_entity(
        self,
        partition_key: str,
        row_key: str,
        fields: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Actualiza parcialmente una entidad conservando sus claves."""
        self._validate_keys(partition_key, row_key)
        if not fields:
            raise ValueError("Debe indicar al menos un campo para actualizar")

        try:
            entity = self._table_client.get_entity(
                partition_key=partition_key,
                row_key=row_key,
            )
            for key, value in fields.items():
                if key not in {"PartitionKey", "RowKey"}:
                    entity[key] = self._serialize_value(value)
            entity["updatedAt"] = datetime.now(timezone.utc)
            self._table_client.update_entity(entity=entity, mode=UpdateMode.MERGE)
            return dict(entity)
        except ResourceNotFoundError:
            raise
        except Exception as exc:
            logging.exception(
                "Error actualizando entidad Table Storage table_name=%s "
                "partition_key=%s row_key=%s",
                self._config.table_name,
                partition_key,
                row_key,
            )
            raise RuntimeError(f"Error actualizando la entidad: {exc}") from exc

    def _validate_keys(self, partition_key: str, row_key: str) -> None:
        if not partition_key or not row_key:
            raise ValueError("PartitionKey y RowKey son obligatorios")

    def _serialize_value(self, value: Any) -> Any:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=True, default=str)
        return value

    def _build_healthcheck_error_entity(self, payload: dict) -> dict:
        source = payload.get("source")
        error_type = payload.get("error_type")
        error_message = payload.get("error_message")
        partition_key = datetime.now(timezone.utc).strftime("%Y%m%d")
        registry_time = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        row_key = f"{registry_time}-{uuid.uuid4().hex}"

        if not source or not error_type or not error_message:
            raise ValueError(
                "source, error_type y error_message son obligatorios para registrar errores"
            )

        self._validate_keys("ERROR", row_key)

        entity = {
            "PartitionKey": partition_key,
            "RowKey": row_key,
            "source": source,
            "error_type": error_type,
            "error_message": error_message,
            "is_notified": False
        }

        for key, value in payload.items():
            if key in {"source", "error_type", "error_message"}:
                continue
            if value is not None:
                entity[key] = self._serialize_value(value)

        return entity


    def create_entity(self, table_type: str, payload: dict) -> dict:
        if table_type != "healthcheckerrors_table":
            raise ValueError(f"Tipo de entidad no soportado: {table_type!r}")

        entity = self._build_healthcheck_error_entity(payload)

        try:
            self._table_client.create_entity(entity)
            logging.info(
                f"Entidad creada en Table Storage table_name={self._config.table_name} "
                f"table_type={table_type} partition_key={entity.get('PartitionKey')} "
                f"row_key={entity.get('RowKey')}"
            )
            return entity
        except ResourceExistsError as e:
            raise ValueError(
                "El registro ya se encuentra en Table Storage "
                f"(PartitionKey={entity.get('PartitionKey')!r}, RowKey={entity.get('RowKey')!r})"
            ) from e
        

    def get_invoices_pendiente(self) -> list[Dict[str, Any]]:
        filter_query = "status eq 'PENDIENTE_SAP'"

        try:
            entities = self._table_client.query_entities(
                query_filter=filter_query
            )
            return [dict(entity) for entity in entities]

        except Exception as e:
            logging.exception(
                f"Error consultando facturas pendientes table_name={self._config.table_name}"
            )
            raise RuntimeError(
                f"Error consultando facturas pendientes: {str(e)}"
            ) from e

