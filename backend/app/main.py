"""组装学习服务的路由和静态阅读器，并管理应用启动与关闭。"""

from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from app.api.bookmarks import router as bookmarks_router
from app.api.presence import router as presence_router
from app.api.reading_memory import router as word_memory_router
from app.api.speech import router as speech_router
from app.api.sentence_reading import router as sentence_reading_router
from app.api.accounts import router as accounts_router
from app.api.avatars import router as avatars_router
from app.api.admin import router as admin_router
from app.api.monitor import router as monitor_router, reader_events
from app.services import visit_log
from app.services.lexical_entries import prepare_english_dictionary
from app.core.identity import bind_identity
from fastapi.staticfiles import StaticFiles
from app.api.insights import recommendations_router, router as insights_router
from app.api.context_ai import router as context_ai_router
from app.api.editions import router as editions_router
from app.api.catalog import router as catalog_router
from app.api.catalog_status import router as catalog_status_router
from app.api.shelf import router as shelf_router
from app.api.library import router as library_router
from fastapi.responses import HTMLResponse, FileResponse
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
    prepare_english_dictionary()
    if settings.monitor_credential.get_secret_value():
        visit_log.initialize()
    yield

app = FastAPI(
    title=settings.app_name,
    version="1.1.0",
    description="知阅 LinguaFlow — 多语种外刊阅读与学习助手",
    lifespan=lifespan,
    dependencies=[Depends(bind_identity), Depends(visit_log.observe, scope="function")],
)
app.mount("/assets", StaticFiles(directory=Path(__file__).parent / "static" / "assets"), name="assets")
app.include_router(bookmarks_router, prefix="/api/v1")
app.include_router(presence_router, prefix="/api/v1")
app.include_router(word_memory_router, prefix="/api/v1")
app.include_router(speech_router, prefix="/api/v1")
app.include_router(sentence_reading_router, prefix="/api/v1")
app.include_router(accounts_router, prefix="/api/v1")
app.include_router(avatars_router, prefix="/api/v1")
app.include_router(admin_router)
app.include_router(monitor_router)
app.include_router(reader_events)
app.include_router(insights_router, prefix="/api/v1")
app.include_router(recommendations_router, prefix="/api/v1")
app.include_router(context_ai_router, prefix="/api/v1")
app.include_router(editions_router, prefix="/api/v1")
app.include_router(catalog_router, prefix="/api/v1")
app.include_router(catalog_status_router, prefix="/api/v1")
app.include_router(shelf_router, prefix="/api/v1")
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


@app.get("/reader-sw.js", include_in_schema=False)
def reader_worker():
    return FileResponse(Path(__file__).parent / "static/assets/reader-sw.js",
                        media_type="text/javascript", headers={"Cache-Control":"no-cache"})
