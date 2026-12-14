"""FastAPI application: `uvicorn verdantmol_api.main:app`."""

from fastapi import FastAPI

from verdantmol_api.endpoints import (
    assistant,
    catdcd,
    files,
    how,
    ion_rdf,
    md,
    mdconvert,
    stability,
    structure,
    structure_tools,
    summary,
    system,
    tasks,
    viewer,
)


def build_app() -> FastAPI:
    """Create the app and mount every endpoint router."""
    api = FastAPI(title="VerdantMol API", version="0.1.0")
    for module in (
        assistant,
        files,
        how,
        system,
        tasks,
        summary,
        viewer,
        structure_tools,
        stability,
        structure,
        ion_rdf,
        mdconvert,
        catdcd,
        md,
    ):
        api.include_router(module.router)

    @api.get("/api/health")
    def health() -> dict:
        """Liveness check: answers while the server is up."""
        return {"ok": True}

    return api


app = build_app()
