import logging
import time
from datetime import datetime, timedelta

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

logger = logging.getLogger(__name__)

_SELECTORS_RECIBIDOS = [
    (By.XPATH, "//a[contains(., 'Recibidos')]"),
    (By.CSS_SELECTOR, "a[href*='recibidos']"),
    (By.XPATH, "//a[contains(text(), 'Recibidos')]"),
    (By.XPATH, "//button[contains(text(), 'Recibidos')]"),
    (By.XPATH, "//button[contains(., 'Recibidos')]"),
    (By.CSS_SELECTOR, "[class*='recibidos']"),
    (By.XPATH, "//*[text()='Recibidos']"),
]

_SELECTORS_CSV = [
    (By.XPATH, "//div[@title='Exportar como CSV']"),
    (By.XPATH, "//button[contains(@title, 'CSV')]"),
    (By.XPATH, "//*[contains(text(), 'CSV')]"),
    (By.XPATH, "//button[contains(text(), 'Exportar')]"),
    (By.CSS_SELECTOR, "[title*='CSV']"),
    (By.CSS_SELECTOR, "[title*='Exportar']"),
]


def navigate_to_mis_comprobantes(driver):
    """Busca 'Mis Comprobantes' en el buscador del portal y cambia a la nueva ventana."""
    wait = WebDriverWait(driver, 10)
    service_name = "Mis Comprobantes"

    search_box = wait.until(EC.element_to_be_clickable((By.ID, "buscadorInput")))
    search_box.clear()
    search_box.send_keys(service_name)
    time.sleep(3)

    results = wait.until(EC.presence_of_all_elements_located(
        (By.XPATH, f"//*[contains(text(), '{service_name}')]")
    ))
    for el in results:
        if el.is_displayed():
            driver.execute_script("arguments[0].click();", el)
            break

    # Popup opcional "Agregar Servicio"
    try:
        confirm_btn = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'Continuar')]"))
        )
        driver.execute_script("arguments[0].click();", confirm_btn)
    except Exception:
        pass

    wait.until(EC.number_of_windows_to_be(2))
    driver.switch_to.window(driver.window_handles[1])
    logger.info("Ventana activa: %s", driver.title)

def click_area_nombre_empresa(driver):
    wait = WebDriverWait(driver, 10)
    empresa_link = wait.until(
        EC.element_to_be_clickable(
            (
                By.XPATH,
                "//h3[contains(text(),'GLEBA')]", # TODO GESTIONAR LA NUEVA EMPRESA
            )
        )
    )
    empresa_link.click()
    logger.info("Empresa SOYCHU seleccionada.")

def click_recibidos(driver):
    """Navega a la sección Recibidos dentro de Mis Comprobantes."""
    time.sleep(10)  # La página tarda en renderizar completamente
    for selector_type, selector_value in _SELECTORS_RECIBIDOS:
        try:
            btn = WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((selector_type, selector_value))
            )
            driver.execute_script("arguments[0].click();", btn)
            logger.info("Recibidos: click exitoso.")
            return
        except Exception:
            continue
    raise Exception("No se encontró el botón 'Recibidos'.")


def set_date_range(driver, days:int= 3):
    """Establece el rango de fecha de emisión (hoy - N días)."""
    wait = WebDriverWait(driver, 10)
    hoy = datetime.now()
    desde = hoy - timedelta(days=days)
    rango = f"{desde.strftime('%d/%m/%Y')} - {hoy.strftime('%d/%m/%Y')}"

    rango_input = wait.until(EC.element_to_be_clickable((By.ID, "fechaEmision")))
    rango_input.click()
    time.sleep(0.5)
    rango_input.send_keys(Keys.CONTROL + "a")
    rango_input.send_keys(Keys.BACKSPACE)
    time.sleep(0.5)
    rango_input.send_keys(rango)
    rango_input.send_keys(Keys.ENTER)
    rango_input.send_keys(Keys.TAB)
    time.sleep(1)
    logger.info("Rango de fechas: %s", rango)


def click_buscar(driver):
    """Ejecuta la búsqueda de comprobantes."""
    wait = WebDriverWait(driver, 10)
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    time.sleep(1)
    btn = wait.until(EC.element_to_be_clickable((By.ID, "buscarComprobantes")))
    driver.execute_script("arguments[0].click();", btn)
    logger.info("Busqueda iniciada.")


def click_export_csv(driver):
    """Hace click en el botón de exportar CSV."""
    time.sleep(3)  # Esperar que cargue la tabla de resultados
    for selector_type, selector_value in _SELECTORS_CSV:
        try:
            btn = WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((selector_type, selector_value))
            )
            driver.execute_script("arguments[0].click();", btn)
            logger.info("Exportacion CSV iniciada.")
            return
        except Exception:
            continue
    raise Exception("No se encontró el botón de exportación CSV.")
