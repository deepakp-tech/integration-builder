"""Serve the built frontend. It only handles requests no API route matched, so /api behaves as it
does without a build. Client routes get ``index.html``; a missing file stays a 404."""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import Receive, Scope, Send

UI_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def mount_ui(app: FastAPI, ui_dir: Path) -> None:
    if not (ui_dir / "index.html").is_file():
        return
    files = StaticFiles(directory=ui_dir)
    unmatched = app.router.default

    async def serve(scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        api = path == "/api" or path.startswith("/api/")
        if scope["type"] != "http" or api or scope["method"] not in ("GET", "HEAD"):
            await unmatched(scope, receive, send)
            return
        relative = files.get_path(scope)
        try:
            response = await files.get_response(relative, scope)
        except HTTPException as e:
            if e.status_code != 404 or Path(relative).suffix:
                await unmatched(scope, receive, send)
                return
            response = await files.get_response("index.html", scope)
        await response(scope, receive, send)

    app.router.default = serve
