"""FastAPI application: puts together the routes, the background jobs and the page."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from importlib import resources
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from asamblea import __version__
from asamblea.config import Settings
from asamblea.engine.bootstrap import initialise
from asamblea.engine.db import connect
from asamblea.engine.errors import Conflict, NotFound, UserError
from asamblea.engine.questions import mark_abandoned_questions
from asamblea.engine.reviews import mark_abandoned
from asamblea.texts import text
from asamblea.web.events import EventBroker
from asamblea.web.jobs import ReviewJobs
from asamblea.web.routes import book, catalog, libraries, projects, reviews, teams, templates
from asamblea.web.security import local_only_middleware

STATIC_DIR = Path(str(resources.files("asamblea.web") / "static"))

# On closing, how long open pages get before their connections are cut. The live
# view never ends by itself, so without a limit the server would never stop.
SHUTDOWN_GRACE_SECONDS = 2


class RevalidatedStaticFiles(StaticFiles):
    """Static files the browser checks again on every load, so an update is never stale."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def _check_library_folders(db_path: Path) -> None:
    from asamblea.engine import library

    conn = connect(db_path)
    try:
        for (workspace_id,) in conn.execute("SELECT id FROM workspace").fetchall():
            library.sync_workspace(conn, workspace_id)
    except Exception:  # a folder that cannot be read never stops the app: it is checked again later
        logging.getLogger(__name__).exception("checking library folders")
    finally:
        conn.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(settings.db_path)
        try:
            app.state.startup = initialise(conn)
            # Nothing runs yet (the command line holds the data folder's lock, so no other
            # server uses it): a review marked as running was cut off when the app closed.
            mark_abandoned(conn)
            mark_abandoned_questions(conn)
        finally:
            conn.close()
        # Linked library folders are checked when the app opens, without delaying it.
        threading.Thread(target=_check_library_folders, args=(settings.db_path,), daemon=True).start()
        yield

    app = FastAPI(title="Asamblea", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.broker = EventBroker()
    app.state.jobs = ReviewJobs(settings.db_path, app.state.broker, settings.demo_delay)
    app.middleware("http")(local_only_middleware(extra_hosts=[settings.host]))

    _answer_errors(app)
    for module in (book, catalog, libraries, projects, reviews, teams, templates):
        app.include_router(module.router)
    app.mount("/static", RevalidatedStaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def page() -> FileResponse:
        # A single page; screens are chosen in the browser (#/proyecto/1, #/revision/3...).
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def _answer_errors(app: FastAPI) -> None:
    """What the engine says cannot be done, answered the same way by every route."""

    @app.exception_handler(NotFound)
    def not_found(request, error: NotFound) -> JSONResponse:
        return JSONResponse({"detail": text(error.text_key)}, status_code=404)

    @app.exception_handler(Conflict)
    def conflict(request, error: Conflict) -> JSONResponse:
        return JSONResponse({"detail": text(error.text_key)}, status_code=409)

    @app.exception_handler(UserError)
    def user_error(request, error: UserError) -> JSONResponse:
        message = text(f"errors.{error.area}.{error.code}", detail=error.detail)
        return JSONResponse({"detail": {"code": error.code, "message": message}}, status_code=422)
