"""FastAPI application entry point."""

from fastapi import FastAPI

app = FastAPI(title="URL Monitor")


@app.get("/health")
def health() -> dict[str, str]:
    """Report whether the API process is healthy."""
    return {"status": "ok"}
