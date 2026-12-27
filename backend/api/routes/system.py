"""NeuroVision AI — System Route"""
import time

import psutil
from fastapi import APIRouter
from pydantic import BaseModel, Field

from config.settings import settings
from core.streaming.manager import stream_manager

router = APIRouter()

@router.get("/status")
async def system_status():
    cpu = psutil.cpu_percent(interval=None)
    mem = psutil.virtual_memory()
    gpu_info = {}
    try:
        import GPUtil
        gpus = GPUtil.getGPUs()
        if gpus:
            gpu_info = {"name": gpus[0].name, "load": gpus[0].load * 100, "memory_util": gpus[0].memoryUtil * 100}
    except Exception:
        pass
    return {
        "timestamp": time.time(),
        "cpu_percent": cpu,
        "memory_percent": mem.percent,
        "memory_gb": round(mem.used / 1e9, 2),
        "gpu": gpu_info,
        "ai_pipeline_ready": stream_manager.is_initialized,
        "active_cameras": stream_manager.active_camera_count,
        "stream_statuses": stream_manager.get_stream_status(),
    }

class RuntimeSettings(BaseModel):
    """Settings that can change while the server runs. They return to the .env values after a restart."""
    confidence_threshold: float = Field(ge=0.05, le=0.95)
    iou_threshold: float = Field(ge=0.05, le=0.95)
    target_fps: int = Field(ge=1, le=60)
    jpeg_quality: int = Field(ge=30, le=100)
    loiter_time: int = Field(ge=5, le=3600)
    abandoned_time: int = Field(ge=5, le=3600)
    crowd_threshold: float = Field(ge=0.1, le=1)
    max_persons: int = Field(ge=1, le=1000)


PLACES = {
    "confidence_threshold": (settings.ai, "confidence_threshold"),
    "iou_threshold": (settings.ai, "iou_threshold"),
    "target_fps": (settings.streaming, "target_fps"),
    "jpeg_quality": (settings.streaming, "jpeg_quality"),
    "loiter_time": (settings.alerts, "loiter_time_threshold"),
    "abandoned_time": (settings.alerts, "abandoned_time_threshold"),
    "crowd_threshold": (settings.alerts, "crowd_density_threshold"),
    "max_persons": (settings.alerts, "max_persons_threshold"),
}


@router.get("/settings")
async def get_runtime_settings() -> RuntimeSettings:
    return RuntimeSettings(**{name: getattr(group, field) for name, (group, field) in PLACES.items()})


@router.put("/settings")
async def set_runtime_settings(body: RuntimeSettings) -> RuntimeSettings:
    for name, (group, field) in PLACES.items():
        setattr(group, field, getattr(body, name))
    return body


@router.get("/info")
async def system_info():
    import platform
    info = {"platform": platform.platform(), "python": platform.python_version()}
    try:
        import torch
    except ImportError:
        return {**info, "cuda_available": False, "cuda_device": None, "torch_version": "not installed"}
    return {
        **info,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "torch_version": torch.__version__,
    }
