import logging
from datetime import datetime

from arca_scraper.auth import login
from arca_scraper.browser import create_driver
from arca_scraper.config import get_optional_env
from arca_scraper.key_vault import KeyVaultClient
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

logger = logging.getLogger(__name__)

EVENT_1 = "productId"
EVENT_2 = "productCodeId"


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


def _fill_text(driver, label, value):
    if value is None:
        raise ValueError(f"El payload no trae un valor para '{label}'.")

    control = _find_control_by_label(driver, label)
    if not control.is_enabled():
        raise RuntimeError(f"El campo '{label}' está deshabilitado.")

    text = str(value)

    # Algunos formularios usan un input HTML de tipo date, que requiere AAAA-MM-DD.
    if control.get_attribute("type") == "date":
        text = datetime.strptime(text, "%d/%m/%Y").strftime("%Y-%m-%d")

    control.clear()
    control.send_keys(text)


def _select_by_value(driver, label, value):
    if value is None:
        raise ValueError(f"El payload no trae un valor para '{label}'.")

    control = _find_control_by_label(driver, label)
    if control.tag_name.lower() != "select":
        raise RuntimeError(
            f"'{label}' no es un selector HTML estándar; hay que adaptar "
            "la selección al control de TrazaAgro."
        )

    Select(control).select_by_value(str(value))


def _select_by_text(driver, label, visible_text):
    control = _find_control_by_label(driver, label)
    if control.tag_name.lower() != "select":
        raise RuntimeError(
            f"'{label}' no es un selector HTML estándar; hay que adaptar "
            "la selección al control de TrazaAgro."
        )

    Select(control).select_by_visible_text(visible_text)


def fill_importacion_form(driver, event_type, payload):
    """
    Llena el formulario de importación que ya está abierto.
    No pulsa 'Declarar Importación'.
    """
    if event_type not in {EVENT_1, EVENT_2}:
        raise ValueError(f"Tipo de evento no válido: {event_type!r}")

    # Campos compartidos por ambos eventos.
    _fill_text(driver, "Fecha de Importación", payload.get("importationDate"))
    _fill_text(driver, "Número de Lote", payload.get("batchId"))
    _fill_text(driver, "Fecha de Elaboración", payload.get("elaborationDate"))
    _fill_text(driver, "Fecha de Vencimiento", payload.get("expirationDate"))

    # Según confirmaste, el depósito es propio.
    _select_by_text(driver, "Depósito Propio/Externo", "Propio")
    deposit_label = (
        "Depósito" if event_type == EVENT_1 else "Depósito de Ingreso"
    )
    _select_by_value(driver, deposit_label, payload.get("depositId"))

    if event_type == EVENT_1:
        _fill_text(driver, "Cantidad a Importar", payload.get("amount"))
        _select_by_value(driver, "Unidad (Kgs/Lts)", payload.get("unitId"))
    else:
        # En el Evento 2, amount representa cantidad de envases.
        _fill_text(
            driver,
            "Cantidad de Envases a Importar",
            payload.get("amount"),
        )

    logger.info(
        "Formulario completado sin declarar la importación. event_type=%s",
        event_type,
    )

    return {
        "event_type": event_type,
        "form_filled": True,
        "submitted": False,
    }

def _find_visible_text(driver, text, contains=False):
    if contains:
        condition = f"contains(normalize-space(.), '{text}')"
    else:
        condition = f"normalize-space(.)='{text}'"

    xpath = f"//*[self::button or self::a or @role='button' or self::li][{condition}]"

    for element in driver.find_elements(By.XPATH, xpath):
        if element.is_displayed():
            return element

    return False


def _click_visible_text(driver, text, timeout=20, contains=False):
    element = WebDriverWait(driver, timeout).until(
        lambda current: _find_visible_text(current, text, contains)
    )
    element.click()
    return element


def navigate_and_fill_importacion(driver, event_type, payload):
    """
    Espera un navegador ya autenticado. Navega hasta el formulario,
    lo llena y se detiene sin declarar la importación.
    """
    from selenium.webdriver.common.keys import Keys

    if event_type not in {EVENT_1, EVENT_2}:
        raise ValueError(f"Tipo de evento no válido: {event_type!r}")

    plant_id = payload.get("plantId")
    if not plant_id:
        raise ValueError("El payload no contiene plantId.")

    # Abrir la aplicación TrazaAgro con la sesión ya iniciada.
    driver.get("https://portalcf.cloud.afip.gob.ar/portal/app/")

    # Buscar TrazaAgro en la página de aplicaciones.
    def find_search_box(current_driver):
        for box in current_driver.find_elements(By.XPATH, "//input"):
            if not box.is_displayed() or not box.is_enabled():
                continue

            hint = " ".join([
                box.get_attribute("placeholder") or "",
                box.get_attribute("aria-label") or "",
            ]).lower()

            if "buscar" in hint or "search" in hint:
                return box

        return False

    search_box = WebDriverWait(driver, 30).until(find_search_box)
    search_box.clear()
    search_box.send_keys("TrazaAgro")

    _click_visible_text(driver, "TrazaAgro", timeout=180, contains=True)
    _click_visible_text(driver, "RSGLEBA", timeout=180)

    # Entrar a la sección correcta según el evento.
    _click_visible_text(driver, "Gestión", timeout=60)

    section = "Ingredientes Activos" if event_type == EVENT_1 else "Productos Formulados"
    _click_visible_text(driver, section, timeout=30)
    _click_visible_text(driver, "Importar", timeout=30)

    # Buscar el registro SENASA indicado por plantId.
    registry_field = _find_control_by_label(driver, "N° Registro SENASA")
    registry_field.clear()
    registry_field.send_keys(str(plant_id))

    buscar_button = _find_visible_text(driver, "Buscar")
    if buscar_button:
        buscar_button.click()
    else:
        registry_field.send_keys(Keys.ENTER)

    # Seleccionar Importar en el resultado del catálogo.
    _click_visible_text(driver, "Importar", timeout=60)

    # Esperar hasta que aparezca el formulario de declaración.
    _find_control_by_label(driver, "Fecha de Importación", timeout=60)

    return fill_importacion_form(driver, event_type, payload)

def _get_login_credentials():
    vault_url = get_optional_env("KEY-VAULT-URL")

    if vault_url:
        key_vault = KeyVaultClient(vault_url=vault_url)
        return (
            key_vault.get_secret("ARCA-CUIT"),
            key_vault.get_secret("ARCA-PASSWORD"),
        )

    cuit = get_optional_env("CUIT")
    password = get_optional_env("AFIP_CLAVE")

    if not cuit or not password:
        raise RuntimeError(
            "Faltan credenciales: configura KEY-VAULT-URL o "
            "las variables CUIT y AFIP_CLAVE."
        )

    return cuit, password


def run_importacion_scraper(event_type, payload, headless=True):
    login_cuit, password = _get_login_credentials()
    driver = create_driver(headless=headless)

    try:
        login(driver, user=login_cuit, password=password)

        return navigate_and_fill_importacion(
            driver=driver,
            event_type=event_type,
            payload=payload,
        )
    finally:
        driver.quit()

    