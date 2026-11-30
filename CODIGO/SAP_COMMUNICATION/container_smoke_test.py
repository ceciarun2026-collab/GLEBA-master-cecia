import json
import logging
import os

from arca_scraper.senasa_importacion import run_importacion_scraper

logging.basicConfig(level=logging.INFO)

event_type = os.environ["SENASA_TEST_EVENT"]
payload = json.loads(os.environ["SENASA_TEST_PAYLOAD"])

result = run_importacion_scraper(
    event_type=event_type,
    payload=payload,
    headless=os.getenv("HEADLESS", "true").lower() == "true",
)

logging.info("Resultado de prueba: %s", json.dumps(result, ensure_ascii=False))

if result.get("form_filled") is not True:
    raise RuntimeError("El scraper no confirmó que completó el formulario.")