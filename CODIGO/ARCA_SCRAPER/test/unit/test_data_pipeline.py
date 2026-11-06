"""
python -m test.unit.test_data_pipeline
"""
from pathlib import Path

import pandas as pd

from app.data_pipeline import (
    build_row_key,
    dataframe_to_entities,
    dedupe_entities,
    load_csv_dataframe,
    normalize_dataframe_columns,
    parse_partition_key,
)


def main() -> None:
    dataframe = pd.DataFrame(
        [
            {
                "Fecha de Emision": "2025-07-10",
                "Nro. Doc. Emisor": "20304050607",
                "Punto de Venta": "1",
                "Numero Desde": "123",
            }
        ]
    )

    normalized = normalize_dataframe_columns(dataframe)
    assert "fecha_de_emision" in normalized.columns

    entities = dataframe_to_entities(normalized)
    assert len(entities) == 1
    entity = entities[0]
    assert entity["PartitionKey"] == "20250710"
    assert entity["RowKey"] == "20304050607-000100000123"
    assert entity["status"] == "PENDIENTE_SAP"

    assert parse_partition_key("10/07/2025") == "20250710"
    assert build_row_key(
        {
            "nro_doc_emisor": "20304050607",
            "punto_de_venta": "1",
            "numero_desde": "123",
        }
    ) == "20304050607-000100000123"

    deduped = dedupe_entities(entities + entities)
    assert len(deduped) == 1

    csv_path = Path("test/output/unit_sample.csv")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_text("Fecha de Emision;Nro. Doc. Emisor\n2025-07-10;20304050607\n", encoding="utf-8")
    loaded = load_csv_dataframe(str(csv_path))
    assert not loaded.empty

    print("test_data_pipeline OK")


if __name__ == "__main__":
    main()
