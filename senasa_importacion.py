import logging
import re
import unicodedata
from datetime import datetime

from arca_scraper.auth import login
from arca_scraper.browser import create_driver
from arca_scraper.config import get_optional_env
from arca_scraper.key_vault import KeyVaultClient
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

logger = logging.getLogger(__name__)

EVENT_1 = "productId"      # Alta_Importar_AI
EVENT_2 = "productCodeId"  # Alta_Importar_FP

PORTAL_URL = "https://portalcf.cloud.afip.gob.ar/portal/app/"
TRAZAAGRO_BASE = "https://aps2.senasa.gov.ar/agrotraza/src/app/"
# URL confirmada en la captura (barra de estado al pasar por Importar de AI).
IMPORT_AI_URL = TRAZAAGRO_BASE + "?action=showImportAI"


def _norm(text):
    """Minúsculas, sin tildes y con espacios simples ("Gestión" == "Gestion")."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(text.split()).casefold()


# --------------------------------------------------------------------------- #
# Utilidades de búsqueda de controles
# --------------------------------------------------------------------------- #
def _find_control_by_label(driver, label, timeout=15):
    """Busca el input/select visible que sigue a una etiqueta del formulario."""
    labels_to_try = (label, f"{label}:")

    def find_control(current_driver):
        for text in labels_to_try:
            xpath = (
                "//*[self::label or self::span or self::div]"
                f"[normalize-space(.)='{text}']"
            )
            for label_element in current_driver.find_elements(By.XPATH, xpath):
                if not label_element.is_displayed():
                    continue
                controls = label_element.find_elements(
                    By.XPATH,
                    "following::*[self::input or self::textarea or self::select][1]",
                )
                if controls and controls[0].is_displayed():
                    return controls[0]
        return False

    try:
        return WebDriverWait(driver, timeout).until(find_control)
    except TimeoutException as exc:
        raise RuntimeError(
            f"No encontré un control visible junto a la etiqueta '{label}'."
        ) from exc


def _find_visible_text(driver, text, contains=False, root_xpath=""):
    target = _norm(text)
    xpath = root_xpath + (
        "//*[self::button or self::a or @role='button' or @role='option' "
        "or self::li or self::input[@type='submit' or @type='button']]"
    )
    for element in driver.find_elements(By.XPATH, xpath):
        if not element.is_displayed() or not element.is_enabled():
            continue
        visible_text = _norm(element.text or element.get_attribute("value") or "")
        if (target in visible_text) if contains else (target == visible_text):
            return element
    return False


def _click_visible_text(driver, text, timeout=20, contains=False, root_xpath=""):
    element = WebDriverWait(driver, timeout).until(
        lambda current: _find_visible_text(current, text, contains, root_xpath)
    )
    element.click()
    return element


def _switch_to_newest_window(driver, previous_handles):
    """TrazaAgro puede abrirse en otra pestaña: nos movemos a ella si existe."""
    try:
        WebDriverWait(driver, 10).until(
            lambda d: len(d.window_handles) > len(previous_handles)
        )
    except TimeoutException:
        return  # Se abrió en la misma pestaña.
    new_handles = [h for h in driver.window_handles if h not in previous_handles]
    driver.switch_to.window(new_handles[-1])
    logger.info("Cambio a la pestaña nueva de TrazaAgro.")


# --------------------------------------------------------------------------- #
# Formulario
# --------------------------------------------------------------------------- #
def _fill_text(driver, label, value):
    if value is None:
        raise ValueError(f"El payload no trae un valor para '{label}'.")

    control = _find_control_by_label(driver, label)
    if not control.is_enabled():
        raise RuntimeError(f"El campo '{label}' está deshabilitado.")

    text = str(value)
    if control.get_attribute("type") == "date":
        text = datetime.strptime(text, "%d/%m/%Y").strftime("%Y-%m-%d")

    control.clear()
    control.send_keys(text)


def _select_by_value(driver, label, value):
    if value is None:
        raise ValueError(f"El payload no trae un valor para '{label}'.")
    control = _find_control_by_label(driver, label)
    if control.tag_name.lower() != "select":
        raise RuntimeError(f"'{label}' no es un <select> estándar.")
    Select(control).select_by_value(str(value))


def _select_by_text(driver, label, visible_text):
    control = _find_control_by_label(driver, label)
    if control.tag_name.lower() != "select":
        raise RuntimeError(f"'{label}' no es un <select> estándar.")
    Select(control).select_by_visible_text(visible_text)


def fill_importacion_form(driver, event_type, payload):
    """Llena el formulario abierto. No pulsa 'Declarar Importación'."""
    if event_type not in {EVENT_1, EVENT_2}:
        raise ValueError(f"Tipo de evento no válido: {event_type!r}")

    _fill_text(driver, "Fecha de Importación", payload.get("importationDate"))
    _fill_text(driver, "Número de Lote", payload.get("batchId"))
    _fill_text(driver, "Fecha de Elaboración", payload.get("elaborationDate"))
    _fill_text(driver, "Fecha de Vencimiento", payload.get("expirationDate"))

    _select_by_text(driver, "Depósito Propio/Externo", "Propio")
    deposit_label = "Depósito" if event_type == EVENT_1 else "Depósito de Ingreso"
    _select_by_value(driver, deposit_label, payload.get("depositId"))

    if event_type == EVENT_1:
        _fill_text(driver, "Cantidad a Importar", payload.get("amount"))
        _select_by_value(driver, "Unidad (Kgs/Lts)", payload.get("unitId"))
    else:
        _fill_text(driver, "Cantidad de Envases a Importar", payload.get("amount"))

    logger.info("Formulario completado sin declarar. event_type=%s", event_type)
    return {
        "event_type": event_type,
        "form_filled": True,
        "submitted": False,
        "movementId": "",
        "mensaje": "Formulario completado (modo prueba, sin declarar).",
    }


# --------------------------------------------------------------------------- #
# Selección de empresa
# --------------------------------------------------------------------------- #
def _normalized_digits(value):
    return re.sub(r"\D", "", str(value or ""))


def _find_gleba_company_option(driver, cuit_digits):
    xpath = "//*[@role='option'] | //option | //li | //button | //a | //div"
    matches = []
    for element in driver.find_elements(By.XPATH, xpath):
        if not element.is_displayed() or not element.is_enabled():
            continue
        label = " ".join((element.text or "").split())
        if not label or len(label) > 180:
            continue
        if (cuit_digits and cuit_digits in _normalized_digits(label)) or \
                "RS:GLEBA" in label.upper():
            matches.append(element)
    if not matches:
        return False
    return min(matches, key=lambda item: len(" ".join(item.text.split())))


def _select_represented_company(driver, cuit, timeout=45):
    cuit_digits = _normalized_digits(cuit)
    if not cuit_digits:
        raise ValueError("El payload no contiene un CUIT para elegir la empresa.")

    WebDriverWait(driver, timeout).until(
        lambda current: "showSelectCompany" in current.current_url
        or bool(current.find_elements(
            By.XPATH,
            "//*[contains(normalize-space(.), 'Cuit Representado (Empresa)')]",
        ))
    )

    selected = False
    for control in driver.find_elements(By.TAG_NAME, "select"):
        if not control.is_displayed() or not control.is_enabled():
            continue
        for option in Select(control).options:
            label = " ".join((option.text or "").split())
            if cuit_digits in _normalized_digits(label) or "RS:GLEBA" in label.upper():
                Select(control).select_by_visible_text(label)
                selected = True
                break
        if selected:
            break

    if not selected:
        control = _find_control_by_label(driver, "Cuit Representado (Empresa)", timeout)
        control.click()
        if control.tag_name.lower() == "input":
            control.send_keys("GLEBA")
        option = WebDriverWait(driver, timeout).until(
            lambda current: _find_gleba_company_option(current, cuit_digits)
        )
        option.click()

    logger.info("Empresa representada RS:GLEBA seleccionada.")
    _click_visible_text(driver, "Ingresar", timeout=timeout)
    WebDriverWait(driver, timeout).until(
        lambda current: "defaultAction" in current.current_url
    )
    logger.info("Panel principal de TrazaAgro cargado.")


# --------------------------------------------------------------------------- #
# Navegación completa
# --------------------------------------------------------------------------- #
def _open_trazaagro(driver):
    driver.get(PORTAL_URL)
    WebDriverWait(driver, 30).until(EC.presence_of_element_located((By.TAG_NAME, "body")))

    previous_handles = list(driver.window_handles)
    # TrazaAgro aparece en "Servicios | Más utilizados" del portal.
    try:
        _click_visible_text(driver, "TrazaAgro", timeout=60, contains=True)
    except TimeoutException:
        # Plan B: usar el buscador "¿Qué necesitás? | Buscá trámites y servicios".
        boxes = driver.find_elements(By.ID, "buscadorInput")
        if not boxes:
            logger.error("No apareció TrazaAgro. title=%s url=%s",
                         driver.title, driver.current_url.split("?")[0])
            raise
        boxes[0].clear()
        boxes[0].send_keys("TrazaAgro")
        _click_visible_text(driver, "TrazaAgro", timeout=30, contains=True)

    _switch_to_newest_window(driver, previous_handles)
    logger.info("TrazaAgro abierto. url=%s", driver.current_url.split("?")[0])


def _open_import_screen(driver, event_type):
    if event_type == EVENT_1:
        logger.info("Abriendo Importar Ingredientes Activos por URL directa.")
        driver.get(IMPORT_AI_URL)
        return

    # Evento 2: por menú (Gestion > Productos Formulados > Importar).
    # Si el menú lateral está colapsado, los textos no son visibles: en ese caso
    # conviene reemplazar esto por la URL directa de "Importar" de Productos
    # Formulados (pasar el mouse sobre el menú y copiar la URL de la barra).
    logger.info("Abriendo Gestion > Productos Formulados > Importar.")
    _click_visible_text(driver, "Gestion", timeout=60)
    _click_visible_text(driver, "Productos Formulados", timeout=30)
    # Tomamos el último "Importar" visible del menú: el de Productos Formulados.
    WebDriverWait(driver, 30).until(
        lambda d: [e for e in d.find_elements(
            By.XPATH, "//a[normalize-space()='Importar']") if e.is_displayed()]
    )
    links = [e for e in driver.find_elements(By.XPATH, "//a[normalize-space()='Importar']")
             if e.is_displayed()]
    links[-1].click()


def navigate_and_fill_importacion(driver, event_type, payload):
    if event_type not in {EVENT_1, EVENT_2}:
        raise ValueError(f"Tipo de evento no válido: {event_type!r}")

    plant_id = payload.get("plantId")
    if not plant_id:
        raise ValueError("El payload no contiene plantId.")

    _open_trazaagro(driver)
    _select_represented_company(driver, payload.get("cuit"), timeout=60)
    _open_import_screen(driver, event_type)

    logger.info("Buscando el registro SENASA plantId=%s.", plant_id)
    registry_field = _find_control_by_label(driver, "N° Registro SENASA", timeout=60)
    registry_field.clear()
    registry_field.send_keys(str(plant_id))

    buscar_button = _find_visible_text(driver, "Buscar")
    if buscar_button:
        buscar_button.click()
    else:
        registry_field.send_keys(Keys.ENTER)

    # Botón verde "Importar" DENTRO de la tabla (no el del menú lateral).
    _click_visible_text(driver, "Importar", timeout=60, root_xpath="//table")

    logger.info("Esperando el formulario de declaración.")
    _find_control_by_label(driver, "Número de Lote", timeout=60)

    return fill_importacion_form(driver, event_type, payload)


def _get_login_credentials():
    vault_url = get_optional_env("KEY-VAULT-URL")
    if vault_url:
        key_vault = KeyVaultClient(vault_url=vault_url)
        return key_vault.get_secret("ARCA-CUIT"), key_vault.get_secret("ARCA-PASSWORD")

    cuit = get_optional_env("CUIT")
    password = get_optional_env("AFIP_CLAVE")
    if not cuit or not password:
        raise RuntimeError(
            "Faltan credenciales: configura KEY-VAULT-URL o las variables CUIT y AFIP_CLAVE."
        )
    return cuit, password


def run_importacion_scraper(event_type, payload, headless=True):
    login_cuit, password = _get_login_credentials()
    driver = create_driver(headless=headless)
    try:
        login(driver, user=login_cuit, password=password)
        return navigate_and_fill_importacion(driver, event_type, payload)
    finally:
        driver.quit()
