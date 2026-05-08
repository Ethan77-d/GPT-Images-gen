from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings, get_settings
from .dragoncode_client import DragonCodeClient
from .image_storage import save_remote_image
from .schemas import (
    GenerationRequest,
    SaveImageRequest,
    SaveImageResponse,
    SubmitResponse,
    TaskResponse,
    WaitGenerationRequest,
)


app = FastAPI(
    title="GPT-Image-2 Generator API",
    version="0.1.0",
    description="Local backend proxy for DragonCode GPT-Image-2.",
)

_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_client(settings: Settings = Depends(get_settings)) -> DragonCodeClient:
    return DragonCodeClient(settings)


@app.get("/api/health")
async def health(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    return {
        "ok": True,
        "base_url": settings.dragoncode_base_url,
        "api_key_configured": bool(settings.dragoncode_api_key),
    }


@app.post("/api/generations", response_model=SubmitResponse)
async def submit_generation(
    request: GenerationRequest,
    client: DragonCodeClient = Depends(get_client),
) -> SubmitResponse:
    task_id, upstream = await client.submit_generation(request)
    return SubmitResponse(task_id=task_id, upstream=upstream)


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: str,
    client: DragonCodeClient = Depends(get_client),
) -> TaskResponse:
    return await client.get_task(task_id)


@app.post("/api/generations/wait", response_model=TaskResponse)
async def generate_and_wait(
    request: WaitGenerationRequest,
    settings: Settings = Depends(get_settings),
    client: DragonCodeClient = Depends(get_client),
) -> TaskResponse:
    task_id, _ = await client.submit_generation(request)
    return await client.wait_for_task(
        task_id,
        timeout_seconds=request.timeout_seconds or settings.wait_timeout_seconds,
        poll_interval_seconds=request.poll_interval_seconds or settings.poll_interval_seconds,
    )


@app.post("/api/images/save", response_model=SaveImageResponse)
async def save_image(
    request: SaveImageRequest,
    settings: Settings = Depends(get_settings),
) -> SaveImageResponse:
    return await save_remote_image(request, settings)
