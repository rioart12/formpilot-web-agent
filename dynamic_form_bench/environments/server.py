"""
Lightweight ASGI Server for DynamicFormBench Local Testing
Serves foundational benchmark forms at predictable endpoints.
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="DynamicFormBench Local Test Server")

FORMS_DIR = Path(__file__).parent / "forms"

@app.get("/")
def index():
    return {
        "benchmark": "DynamicFormBench-Foundations",
        "available_forms": [
            "/forms/f1_static",
            "/forms/f2_conditional",
            "/forms/f4_multihop",
            "/forms/f6_cross_validation",
        ]
    }

@app.get("/forms/f1_static", response_class=FileResponse)
def get_f1():
    return FileResponse(FORMS_DIR / "f1_static_job_app.html", media_type="text/html")

@app.get("/forms/f2_conditional", response_class=FileResponse)
def get_f2():
    return FileResponse(FORMS_DIR / "f2_conditional_scholarship.html", media_type="text/html")

@app.get("/forms/f4_multihop", response_class=FileResponse)
def get_f4():
    return FileResponse(FORMS_DIR / "f4_multihop_customs.html", media_type="text/html")

@app.get("/forms/f6_cross_validation", response_class=FileResponse)
def get_f6():
    return FileResponse(FORMS_DIR / "f6_cross_validation_loan.html", media_type="text/html")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
