from fastapi import FastAPI 
from app.config import settings 

app = FastAPI(title=settings.app_name)

@app.get("/health")
async def get_health():
    return {"status":"ok","environment":settings.environment}