"""FastAPI application for Practice 1: JPEG as a Service.

This module creates a minimal FastAPI app with a health check endpoint.
"""
from fastapi import FastAPI

# Create the FastAPI application with title "practice1"
app = FastAPI(title="practice1")


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint.

    Returns:
        dict: A JSON response with status "ok".
    """
    return {"status": "ok"}