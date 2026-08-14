"""FastAPI application entry point."""

from fastapi import FastAPI

from url_monitor.routers.monitors import router as monitors_router

app = FastAPI(title="URL Monitor")
app.include_router(monitors_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Report whether the API process is healthy."""
    return {"status": "ok"}
