from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.privacy import install_log_masking
from app.routes import router

install_log_masking()

app = FastAPI(title="NiyamaSahaya API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
