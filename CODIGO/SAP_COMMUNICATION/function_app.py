"""
func start --functions nombre_funcion
"""
import json
import logging

import azure.functions as func
from azure.functions import AsgiMiddleware

from shared.functions.api import fastapi_app
from arca_scraper.config import env_bool
from arca_scraper.senasa_importacion import run_importacion_scraper
from shared.functions.sap_callback import send_sap_result

app = func.FunctionApp()
asgi_middleware = AsgiMiddleware(fastapi_app)


@app.route(route="{*routes}", auth_level=func.AuthLevel.ANONYMOUS)
async def arca_mail_invoices_api(
    req: func.HttpRequest,
) -> func.HttpResponse:
    return await asgi_middleware.handle_async(req)


@app.function_name(name="arca_scraper_request_sb_trigger")
@app.service_bus_queue_trigger(
    arg_name="message",
    queue_name="%SCRAPER_REQUEST_QUEUE%",
    connection="POST_INVOICES_SERVICE_BUS",
)
def arca_scraper_request_sb_trigger(
    message: func.ServiceBusMessage,
) -> None:
    payload = json.loads(message.get_body().decode("utf-8"))

    execution_id = payload.get("execution_id")
    event_type = payload.get("event_type")

    if not execution_id:
        raise ValueError("La solicitud del scraper no contiene execution_id.")

    if event_type not in {"productId", "productCodeId"}:
        raise ValueError(f"Tipo de evento no válido: {event_type!r}")

    request_data = payload.get("request", payload)

    result = run_importacion_scraper(
        event_type=event_type,
        payload=request_data,
        headless=env_bool("HEADLESS", default=True),
    )
    if result.get("submitted") is True:
        send_sap_result(request_data, result)
    else:
        logging.info(
            "Modo borrador: formulario completado; no se declaró "
            "ni se envió resultado a SAP. execution_id=%s",
            execution_id,
        )

  #  send_sap_result(request_data, result)

   # logging.info(
    #    "Scraper finalizado y resultado enviado a SAP execution_id=%s",
     #   execution_id,
    #)