from fastapi import FastAPI
from app.api.routes import router

app = FastAPI(title="Gleba Scraper API")
app.include_router(router, prefix="/v1")