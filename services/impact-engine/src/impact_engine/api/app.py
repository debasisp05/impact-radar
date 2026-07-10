"""FastAPI app implementing contracts/impact-api.yaml's 3 endpoints.

`create_app` is a factory so tests can inject a fake DataHub client (no live
MCP subprocess, no network) while `uvicorn impact_engine.api.app:app` gets
the real one via the module-level `app` instance."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from impact_engine.api.catalog import get_asset_detail, search_assets
from impact_engine.api.errors import AnalysisNotFoundError
from impact_engine.api.orchestration import (
    get_events,
    run_change_request,
    run_resolve_candidate,
    run_write_back,
)
from impact_engine.api.schemas import DisambiguationRequiredOut, ParseErrorOut
from impact_engine.api.store import AnalysisStore
from impact_engine.asset_resolver.resolver import FieldNotFoundError
from impact_engine.config import Settings
from impact_engine.datahub_client import DataHubClient
from impact_engine.intent_parser.models import UnsupportedChangeTypeError

SUPPORTED_CHANGE_TYPES = ["rename_column", "drop_column", "deprecate_dataset"]


class ChangeRequestBody(BaseModel):
    text: str


class ResolveCandidateBody(BaseModel):
    urn: str


def _cors_origins() -> list[str]:
    # Not specified by any spec — see the plan's Ambiguities section.
    # Defaults to the frontend's Vite dev port.
    raw = os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


def _parse_error_response(message: str) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=ParseErrorOut(message=message, supported_change_types=SUPPORTED_CHANGE_TYPES).model_dump(),
    )


def create_app(client: DataHubClient | None = None, settings: Settings | None = None) -> FastAPI:
    """If `client` is given, the lifespan uses it as-is (test path — no
    subprocess spawned). Otherwise it opens a real DataHubClient for the
    process lifetime (see the plan: one shared MCP session, not
    one-per-request, for demo-scale simplicity)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings or Settings()
        app.state.store = AnalysisStore()
        if client is not None:
            app.state.client = client
            yield
        else:
            async with DataHubClient(app.state.settings) as real_client:
                app.state.client = real_client
                yield

    app = FastAPI(title="Impact Radar API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/api/change-request")
    async def change_request(body: ChangeRequestBody, request: Request):
        state = request.app.state
        try:
            result = await run_change_request(body.text, state.client, state.settings, state.store)
        except UnsupportedChangeTypeError as exc:
            return _parse_error_response(str(exc))
        except FieldNotFoundError as exc:
            return _parse_error_response(str(exc))

        if isinstance(result, DisambiguationRequiredOut):
            return JSONResponse(status_code=300, content=result.model_dump())
        return result

    @app.post("/api/change-request/{analysis_id}/resolve-candidate")
    async def resolve_candidate_endpoint(analysis_id: str, body: ResolveCandidateBody, request: Request):
        state = request.app.state
        try:
            return await run_resolve_candidate(analysis_id, body.urn, state.client, state.settings, state.store)
        except AnalysisNotFoundError:
            return JSONResponse(status_code=404, content={"message": f"unknown analysis_id: {analysis_id}"})
        except FieldNotFoundError as exc:
            return _parse_error_response(str(exc))

    @app.post("/api/change-request/{analysis_id}/write-back")
    async def write_back_endpoint(analysis_id: str, request: Request):
        state = request.app.state
        try:
            return await run_write_back(analysis_id, state.client, state.store)
        except AnalysisNotFoundError:
            return JSONResponse(status_code=404, content={"message": f"unknown analysis_id: {analysis_id}"})

    @app.get("/api/change-request/{analysis_id}/events")
    async def change_request_events(analysis_id: str, request: Request, since: int = 0):
        """Additive: polls the in-memory execution log for this analysis —
        pipeline-stage lines plus, during write-back, the datahub-enrich
        agent's live turn-by-turn activity. Powers the frontend's real-time
        log pane. Poll with `since=<last next_since seen>` for incremental
        fetches; not part of the 3 frozen core endpoints."""
        state = request.app.state
        try:
            return get_events(analysis_id, since, state.store)
        except AnalysisNotFoundError:
            return JSONResponse(status_code=404, content={"message": f"unknown analysis_id: {analysis_id}"})

    @app.get("/api/assets")
    async def list_assets(request: Request, query: str = "orders", limit: int = 25):
        """Read-only browse for the left-pane tree: datasets matching `query`,
        grouped by platform. Powers the tree roots (columns/docs fetched lazily
        via the per-asset endpoint below)."""
        state = request.app.state
        return await search_assets(query, state.client, limit=limit)

    @app.get("/api/assets/detail")
    async def asset_detail(request: Request, urn: str):
        """Read-only columns + documentation for one asset, fetched when its
        tree node is expanded. URN is a query param (not a path segment):
        DataHub URNs contain slashes/colons/parens that don't survive ASGI
        path routing cleanly."""
        state = request.app.state
        detail = await get_asset_detail(urn, state.client)
        if detail is None:
            return JSONResponse(status_code=404, content={"message": f"unknown asset urn: {urn}"})
        return detail

    return app


app = create_app()
