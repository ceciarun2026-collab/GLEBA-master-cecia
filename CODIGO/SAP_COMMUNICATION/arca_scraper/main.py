"""
python app/main.py
"""
import logging
import os
import sys
from uuid import uuid4

from dotenv import load_dotenv

from arca_scraper.auth import login
from arca_scraper.browser import create_driver
from arca_scraper.comprobantes import (
    click_area_nombre_empresa,
    click_buscar,
    click_export_csv,
    click_recibidos,
    navigate_to_mis_comprobantes,
    set_date_range,
)
from arca_scraper.config import env_bool, env_int, get_optional_env, get_required_env
from arca_scraper.files import cleanup_zip, extract_csv, wait_for_zip
from arca_scraper.key_vault import KeyVaultClient
from arca_scraper.service_bus import publish_entities_uploaded
from arca_scraper.table_storage import error_registry_healthcheck, upload_csv_to_table

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("selenium").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def _get_credentials():
    vault_url = get_optional_env("KEY-VAULT-URL")
    if vault_url:
        try:
            kv = KeyVaultClient(vault_url=vault_url)
            arca_cuit = kv.get_secret("ARCA-CUIT")
            arca_password = kv.get_secret("ARCA-PASSWORD")
            logger.warning("ARCA-CUIT y ARCA-PASSWORD obtenidos")
            return arca_cuit, arca_password
        except Exception as exc:
            logger.warning("Key Vault no disponible, usando variables de entorno: %s", exc)
            raise

    cuit = get_optional_env("CUIT")
    password = get_optional_env("AFIP_CLAVE")
    if not cuit or not password:
        raise RuntimeError(
            "Credenciales no encontradas: configura KEY-VAULT-URL con autenticacion "
            "o las variables CUIT y AFIP_CLAVE."
        )
    logger.info("Credenciales cargadas desde variables de entorno.")
    return cuit, password


def run_scraper(headless=True):
    logger.info("Iniciando scraper (headless=%s).", headless)
    download_dir = os.getcwd()
    driver = create_driver(headless=headless, download_dir=download_dir)
    current_step = "init"
    run_id = str(uuid4())

    try:
        current_step = "credentials"
        arca_cuit, arca_password = _get_credentials()
        days_lookback = env_int("LOOKBACK-DAYS", 10)
        logger.info("Configuracion: lookback=%d dias, download_dir=%s.", days_lookback, download_dir)

        current_step = "login"
        login(driver, user=arca_cuit, password=arca_password)
        current_step = "navigate_to_mis_comprobantes"
        navigate_to_mis_comprobantes(driver)
        # current_step = "click_area_nombre_empresa"
        # click_area_nombre_empresa(driver)
        current_step = "click_recibidos"
        click_recibidos(driver)
        current_step = "set_date_range"
        set_date_range(driver, days=days_lookback)
        current_step = "click_buscar"
        click_buscar(driver)
        current_step = "click_export_csv"
        click_export_csv(driver)

        current_step = "wait_for_zip"
        zip_path = wait_for_zip(download_dir)
        if zip_path:
            current_step = "extract_csv"
            csv_path = extract_csv(zip_path, download_dir)
            if csv_path:
                logger.info("CSV listo: %s", csv_path)
                current_step = "upload_csv_to_table"
                uploaded_count = upload_csv_to_table(csv_path, days_lookback=days_lookback)
                logger.info("Datos enviados al table storage: %d entidades nuevas.", uploaded_count)
                current_step = "publish_entities_uploaded"
                publish_entities_uploaded(
                    uploaded_count=uploaded_count,
                    days_lookback=days_lookback,
                    table_name=get_required_env("TABLE-ARCA-INVOICES"),
                    run_id=run_id,
                )
                logger.info("Evento de finalizacion publicado en Service Bus.")
            cleanup_zip(zip_path)
        else:
            logger.warning("No se descargo ningun ZIP en %s.", download_dir)
    except Exception as exc:
        try:
            error_registry_healthcheck(step=current_step, error=exc)
        except Exception as healthcheck_error:
            logger.exception(
                "No se pudo registrar el error en Table Storage healthcheck: %s",
                healthcheck_error,
            )
        logger.exception("Error durante la ejecucion del scraper.")
        raise
    finally:
        driver.quit()
        logger.info("Scraper finalizado.")


if __name__ == "__main__":
    run_scraper(headless=env_bool("HEADLESS", default=True))
