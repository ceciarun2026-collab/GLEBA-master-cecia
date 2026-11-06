import glob
import logging
import os
import time
import zipfile

logger = logging.getLogger(__name__)


def wait_for_zip(directory, timeout=30, interval=2):
    """Espera hasta que aparezca un .zip en el directorio. Retorna la ruta o None."""
    elapsed = 0
    while elapsed < timeout:
        zips = glob.glob(os.path.join(directory, "*.zip"))
        if zips:
            path = max(zips, key=os.path.getctime)
            logger.info("ZIP detectado: %s", os.path.basename(path))
            return path
        time.sleep(interval)
        elapsed += interval
    return None


def extract_csv(zip_path, extract_to):
    """Extrae el ZIP y retorna la ruta del CSV resultante, o None si no hay CSV."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_to)
    time.sleep(1)
    csvs = glob.glob(os.path.join(extract_to, "*.csv"))
    if not csvs:
        return None
    path = max(csvs, key=os.path.getctime)
    logger.info("CSV extraido: %s", os.path.basename(path))
    return path


def cleanup_zip(zip_path):
    os.remove(zip_path)
    logger.info("ZIP eliminado: %s", os.path.basename(zip_path))
