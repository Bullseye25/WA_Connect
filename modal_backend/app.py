"""Modal.com serverless FastAPI backend for Raza-AI (CPU-only, Volume-backed, zero-sleep while CLI runs)."""
import os
import modal

DATA_DIR = "/data"
KNOWLEDGE_DIR = "/data/knowledge"

app = modal.App("wa-connect-raza-ai")
volume = modal.Volume.from_name("wa-connect-data", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("fastapi[standard]>=0.115.0", "httpx>=0.27.0")
    .add_local_python_source("logic")
)

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        from logic import GroqClient, RazaEngine

        keys = [os.environ.get("GROQ_API_KEY", ""), os.environ.get("GROQ_API_KEY_2", "")]
        models = {
            "reply": os.environ.get("REPLY_MODEL", "openai/gpt-oss-120b"),
            "summary": os.environ.get("SUMMARY_MODEL", "openai/gpt-oss-20b"),
            "vision": os.environ.get("VISION_MODEL", "qwen/qwen3.8-27b"),
            "stt": os.environ.get("STT_MODEL", "whisper-large-v3-turbo"),
        }
        groq = GroqClient(keys=keys, models=models)
        _engine = RazaEngine(
            data_dir=DATA_DIR,
            knowledge_dir=KNOWLEDGE_DIR,
            groq=groq,
            tz=os.environ.get("TIMEZONE", "Europe/London"),
            window=int(os.environ.get("WINDOW_SIZE", "15")),
        )
    return _engine


@app.function(
    image=image,
    cpu=0.25,
    memory=256,
    scaledown_window=300,
    max_containers=4,
    volumes={DATA_DIR: volume},
    secrets=[modal.Secret.from_name("wa-connect-secrets")],
)
@modal.concurrent(max_inputs=8)
@modal.asgi_app()
def web():
    from fastapi import FastAPI, Header, HTTPException
    from pydantic import BaseModel
    from typing import Optional

    api = FastAPI(title="WA_Connect Raza-AI")

    class HandleReq(BaseModel):
        phone: str
        name: str = ""
        kind: str = "text"
        text: str = ""
        media_base64: str = ""
        mime: Optional[str] = None

    @api.get("/health")
    def health():
        return {"ok": True}

    @api.post("/handle")
    def handle(req: HandleReq, authorization: str = Header(default="")):
        expected = os.environ.get("MODAL_AUTH_TOKEN", "")
        if not expected or authorization != f"Bearer {expected}":
            raise HTTPException(status_code=401, detail="Unauthorized")
        volume.reload()
        res = get_engine().handle(req.model_dump())
        volume.commit()
        return res

    return api
