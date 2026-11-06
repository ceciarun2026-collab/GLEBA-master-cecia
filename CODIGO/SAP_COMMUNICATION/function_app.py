"""
func start --functions arca_mail_invoices_api
func start --functions arca_post_invoices_sb_trigger
func start --functions mail_post_invoices_sb_trigger
"""
import json
import logging

import azure.functions as func
from azure.functions import AsgiMiddleware
from shared.client_creation import create_service_bus_clients
from shared.functions.api import fastapi_app
from shared.functions.post_invoices import process_post_invoices

app = func.FunctionApp()

#Create ASGI middleware to connect Azure Function -> FastAPI
asgi_middleware = AsgiMiddleware(fastapi_app)

@app.route(route="{*routes}", auth_level=func.AuthLevel.ANONYMOUS)
async def arca_mail_invoices_api(req: func.HttpRequest) -> func.HttpResponse:
    return await asgi_middleware.handle_async(req)






def _process_service_bus_message(message: func.ServiceBusMessage, source: str) -> None:
    logging.info("%s: mensaje recibido desde Service Bus", source.upper())
    payload = json.loads(message.get_body().decode("utf-8"))
    process_post_invoices(
        source=source,
        message_payload=payload,
        clients=create_service_bus_clients(),
    )
    logging.info("%s: mensaje procesado correctamente", source.upper())


@app.function_name(name="arca_post_invoices_sb_trigger")
@app.service_bus_queue_trigger(
    arg_name="message",
    queue_name="%ARCA_POST_INVOICES_QUEUE%",
    connection="POST_INVOICES_SERVICE_BUS",
)
def arca_post_invoices_sb_trigger(message: func.ServiceBusMessage) -> None:
    _process_service_bus_message(message, "arca")


@app.function_name(name="mail_post_invoices_sb_trigger")
@app.service_bus_queue_trigger(
    arg_name="message",
    queue_name="%MAIL_POST_INVOICES_QUEUE%",
    connection="POST_INVOICES_SERVICE_BUS",
)
def mail_post_invoices_sb_trigger(message: func.ServiceBusMessage) -> None:
    _process_service_bus_message(message, "mail")
    
