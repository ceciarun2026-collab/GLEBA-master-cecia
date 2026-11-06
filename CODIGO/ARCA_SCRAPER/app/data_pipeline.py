import re
import unicodedata
from datetime import datetime
from typing import Iterable
from io import StringIO
from pathlib import Path

import pandas as pd


_RESERVED_COLUMNS = {"PartitionKey", "RowKey", "Timestamp"}


def _normalize_column_name(column_name: str, used_names: set[str]) -> str:
    cleaned_name = unicodedata.normalize("NFKD", (column_name or "").strip())
    cleaned_name = cleaned_name.encode("ascii", "ignore").decode("ascii")
    normalized = re.sub(r"\W+", "_", cleaned_name).lower().strip("_") or "column"
    if normalized[0].isdigit():
        normalized = f"col_{normalized}"
    if normalized in _RESERVED_COLUMNS:
        normalized = f"arca_{normalized}"

    base_name = normalized
    suffix = 1
    while normalized in used_names:
        suffix += 1
        normalized = f"{base_name}_{suffix}"
    used_names.add(normalized)
    return normalized


def normalize_dataframe_columns(dataframe: pd.DataFrame) -> pd.DataFrame:
    renamed = {}
    used_names: set[str] = set()
    for column in dataframe.columns:
        renamed[column] = _normalize_column_name(str(column), used_names)
    return dataframe.rename(columns=renamed)


def _normalize_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " | ".join(str(item).strip() for item in value if item is not None).strip()
    if pd.isna(value):
        return ""
    return str(value).strip()


def normalize_dataframe_values(dataframe: pd.DataFrame) -> pd.DataFrame:
    normalized = dataframe.copy()
    for column in normalized.columns:
        normalized[column] = normalized[column].map(_normalize_value)
    return normalized

def normalize_comprobante_fields(row: dict[str, str]) -> dict[str, str]:
    """Normaliza los campos numéricos de un comprobante individual."""
    normalized = dict(row)
    tipo_de_comprobante = normalized.get("tipo_de_comprobante", "").strip().zfill(3)
    normalized["tipo_de_comprobante"] = tipo_de_comprobante
    normalized["punto_de_venta"] = normalized.get("punto_de_venta", "").strip().zfill(4)
    normalized["numero_desde"] = normalized.get("numero_desde", "").strip().zfill(8)
    normalized["numero_hasta"] = normalized.get("numero_hasta", "").strip().zfill(8)
    return normalized

def replace_column_values(
    dataframe: pd.DataFrame,
    column_name: str,
    value_map: dict[str, str],
) -> pd.DataFrame:
    if column_name not in dataframe.columns or not value_map:
        return dataframe

    normalized = dataframe.copy()
    normalized[column_name] = normalized[column_name].map(
        lambda value: value_map.get(str(value).strip(), str(value).strip())
    )
    return normalized


def _sanitize_csv_line(line: str) -> tuple[str, bool]:
    if "&euro;" not in line:
        return line, False
    return line.replace("&euro;", "EUR"), True


def _read_and_sanitize_csv_lines(csv_path: str) -> tuple[list[str], list[int]]:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            raw_lines = Path(csv_path).read_text(encoding=encoding).splitlines()
            if not raw_lines:
                return [], []

            sanitized_lines = [raw_lines[0]]
            adjusted_lines: list[int] = []

            for line_number, line in enumerate(raw_lines[1:], start=2):
                sanitized_line, changed = _sanitize_csv_line(line)
                if changed:
                    adjusted_lines.append(line_number)
                sanitized_lines.append(sanitized_line)

            return sanitized_lines, adjusted_lines
        except Exception as exc:
            last_error = exc

    raise RuntimeError(f"No se pudo leer el CSV {csv_path}: {last_error}")


def load_csv_dataframe(csv_path: str) -> pd.DataFrame:
    dataframe, _, _ = load_csv_dataframe_with_bad_rows(csv_path)
    return dataframe


def load_csv_dataframe_with_bad_rows(csv_path: str) -> tuple[pd.DataFrame, list[int], list[int]]:
    last_error: Exception | None = None
    try:
        sanitized_lines, adjusted_lines = _read_and_sanitize_csv_lines(csv_path)
        csv_text = "\n".join(sanitized_lines)
        dataframe = pd.read_csv(
            StringIO(csv_text),
            sep=";",
            engine="python",
            dtype=str,
            on_bad_lines="warn",
        )
        dataframe = dataframe.dropna(how="all")
        dataframe = dataframe.fillna("")
        return normalize_dataframe_columns(dataframe), [], adjusted_lines
    except Exception as exc:
        last_error = exc
    raise RuntimeError(f"No se pudo leer el CSV {csv_path}: {last_error}")


def parse_partition_key(raw_date: str) -> str:
    value = (raw_date or "").strip()
    if not value:
        raise RuntimeError("La fila no contiene 'Fecha de Emision', no se puede construir PartitionKey.")

    for date_format in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, date_format).strftime("%Y%m%d")
        except ValueError:
            continue

    digits = re.sub(r"\D", "", value)
    if len(digits) == 8:
        return digits

    raise RuntimeError(f"Fecha de emision invalida para PartitionKey: {raw_date!r}")


def build_row_key(row: dict[str, str]) -> str:
    cuit_emisor = row.get("nro_doc_emisor", "")
    punto_de_venta = row.get("punto_de_venta", "")
    numero_de_comprobante = row.get("numero_desde", "")
    return f"{cuit_emisor}-{punto_de_venta}{numero_de_comprobante}"


def dataframe_to_entities(dataframe: pd.DataFrame) -> list[dict[str, str]]:
    normalized = normalize_dataframe_values(dataframe)
    records = normalized.to_dict(orient="records")
    entities: list[dict[str, str]] = []

    for row in records:
        cleaned_row = {key: "" if value is None else str(value).strip() for key, value in row.items()}
        if not any(cleaned_row.values()):
            continue
        cleaned_row = normalize_comprobante_fields(cleaned_row)
        partition_key = parse_partition_key(cleaned_row.get("fecha_de_emision", ""))
        entity = dict(cleaned_row)
        entity["PartitionKey"] = partition_key
        entity["RowKey"] = build_row_key(entity)
        entity["status"] = "PENDIENTE_SAP"
        entities.append(entity)

    return entities


def dedupe_entities(entities: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    deduped: dict[tuple[str, str], dict[str, str]] = {}
    for entity in entities:
        deduped[(entity["PartitionKey"], entity["RowKey"])] = entity
    return list(deduped.values())
