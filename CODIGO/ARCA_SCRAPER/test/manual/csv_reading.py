"""
python -m test.manual.csv_reading
"""
from pathlib import Path

import pandas as pd
from app.data_pipeline import load_csv_dataframe_with_bad_rows

csv_path = "test/input/comprobantes_consulta_csv_recibidos_193783388_30505000869_20260710-1508 (montos expresados en pesos).csv"

dataframe, _, adjusted_lines = load_csv_dataframe_with_bad_rows(csv_path)
print(dataframe.head(5))
print(dataframe["moneda"].head(5))
print(f"Filas ajustadas: {len(adjusted_lines)}")

if adjusted_lines:
    output_path = Path("test/output/adjusted_rows.csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"line_number": adjusted_lines}).to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )
    print(f"Filas ajustadas guardadas en: {output_path}")
