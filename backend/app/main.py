from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.api.library import router as library_router
from fastapi.responses import HTMLResponse
from pathlib import Path
from app.core.config import settings
from app.core.database import init_db
from app.api.routes import router
from app.api.periodicals import router as periodicals_router
from app.api.contract_routes import router as contract_router
from app.api.agent_routes import router as agent_router

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(
    title=settings.app_name,
    version="1.1.0",
    description="知阅 LinguaFlow — AI 外刊阅读与英语学习助手",
    lifespan=lifespan,
)
app.mount("/assets", StaticFiles(directory=Path(__file__).parent / "static" / "assets"), name="assets")
app.include_router(library_router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")
app.include_router(periodicals_router, prefix="/api/v1")
app.include_router(contract_router, prefix="/api/v1")
app.include_router(agent_router, prefix="/api/v1")

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home():
    """Serve the responsive LinguaFlow reading workspace."""
    page = Path(__file__).parent / "static" / "index.html"
    return HTMLResponse(page.read_text(encoding="utf-8"))
