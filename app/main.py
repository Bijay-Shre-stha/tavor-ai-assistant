from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(title="Tavor AI", description="Answers questions from the Tavor Trail Gear help centre.")
app.include_router(router)
