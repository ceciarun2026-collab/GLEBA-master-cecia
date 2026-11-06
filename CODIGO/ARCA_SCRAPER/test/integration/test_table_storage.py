"""Prueba de integración: carga un CSV local en Azure Table Storage.

Uso:
    python -m test.integration.test_table_storage
    python -m test.integration.test_table_storage ruta/al/archivo.csv

El CSV por defecto debe estar en ``tmp/comprobantes.csv``.
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.table_storage import upload_csv_to_table


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH = PROJECT_ROOT / "tmp" / "comprobantes.csv"


def main() -> None:
    load_dotenv(PROJECT_ROOT / ".env")

    csv_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_CSV_PATH
    if not csv_path.is_absolute():
        csv_path = PROJECT_ROOT / csv_path

    if not csv_path.is_file():
        raise RuntimeError(
            f"No se encontro el CSV en {csv_path}. "
            "Copialo a tmp/comprobantes.csv o indica su ruta como argumento."
        )

    required_settings = (
        "STORAGE-ACCOUNT-NAME",
        "TABLE-ARCA-INVOICES",
    )
    missing_settings = [name for name in required_settings if not os.getenv(name)]
    if missing_settings:
        raise RuntimeError(
            "Faltan variables de entorno para la prueba: "
            + ", ".join(missing_settings)
        )

    days_lookback = int(os.getenv("LOOKBACK-DAYS", "100"))
    uploaded = upload_csv_to_table(
        csv_path=str(csv_path),
        days_lookback=days_lookback,
    )

    print(f"CSV procesado: {csv_path}")
    print(f"Upload finalizado. Entidades nuevas subidas: {uploaded}")


if __name__ == "__main__":
    main()
