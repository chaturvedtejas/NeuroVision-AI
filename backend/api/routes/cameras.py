"""NeuroVision AI — Cameras: create, start, stop, upload a video, heatmap."""
import base64
import uuid
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

import cv2
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config.settings import settings
from core.streaming.manager import CameraConfig, stream_manager
from db.models import Camera, get_db, iso

router = APIRouter()
VIDEO_TYPES = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
CHUNK = 1024 * 1024


class CameraCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    location: Optional[str] = Field(default=None, max_length=500)
    stream_url: str = Field(default="0", max_length=1000)
    tracking_enabled: bool = True
    pose_enabled: bool = True


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    location: Optional[str] = Field(default=None, max_length=500)
    stream_url: Optional[str] = Field(default=None, max_length=1000)
    tracking_enabled: Optional[bool] = None
    pose_enabled: Optional[bool] = None


def check_source(url: str) -> str:
    """Allow webcams, network streams and uploaded videos, but not other files on the server."""
    url = url.strip()
    if url.isdigit() or urlsplit(url).scheme in ("rtsp", "rtsps", "http", "https"):
        return url
    path = Path(url).resolve()
    if path.is_file() and path.is_relative_to(settings.upload_dir.resolve()):
        return str(path)
    raise HTTPException(422, "Use a webcam number, an rtsp:// or http:// address, or upload a video.")


def hide_password(url: str) -> str:
    parts = urlsplit(url)
    if not parts.password:
        return url
    host = parts.netloc.rsplit("@", 1)[1]
    return urlunsplit(parts._replace(netloc=f"{parts.username}:***@{host}"))


def live_status(camera_id: str) -> str:
    status = stream_manager.get_stream_status().get(camera_id, {}).get("status")
    return {"running": "online", "connecting": "online", "error": "error"}.get(status, "offline")


def to_dict(camera: Camera) -> dict:
    stream = stream_manager.get_stream_status().get(camera.id, {})
    is_file = Path(camera.stream_url).is_absolute()
    return {
        "id": camera.id,
        "name": camera.name,
        "location": camera.location,
        "stream_url": "uploaded video" if is_file else hide_password(camera.stream_url),
        "status": live_status(camera.id),
        "error": stream.get("error"),
        "fps": stream.get("fps", 0.0),
        "detection_enabled": camera.detection_enabled,
        "tracking_enabled": camera.tracking_enabled,
        "pose_enabled": camera.pose_enabled,
        "created_at": iso(camera.created_at),
    }


async def find(camera_id: str, db: AsyncSession) -> Camera:
    query = select(Camera).where(Camera.id == camera_id).options(selectinload(Camera.zones))
    camera = (await db.execute(query)).scalar_one_or_none()
    if not camera:
        raise HTTPException(404, "Camera not found")
    return camera


@router.get("")
async def list_cameras(db: AsyncSession = Depends(get_db)):
    cameras = (await db.execute(select(Camera).order_by(Camera.created_at))).scalars()
    return [to_dict(camera) for camera in cameras]


@router.post("", status_code=201)
async def create_camera(body: CameraCreate, db: AsyncSession = Depends(get_db)):
    camera = Camera(**{**body.model_dump(), "stream_url": check_source(body.stream_url)})
    db.add(camera)
    await db.flush()
    await db.refresh(camera)
    return to_dict(camera)


@router.get("/{camera_id}")
async def get_camera(camera_id: str, db: AsyncSession = Depends(get_db)):
    return to_dict(await find(camera_id, db))


@router.patch("/{camera_id}")
async def update_camera(camera_id: str, body: CameraUpdate, db: AsyncSession = Depends(get_db)):
    camera = await find(camera_id, db)
    changes = body.model_dump(exclude_none=True)
    if "stream_url" in changes:
        changes["stream_url"] = check_source(changes["stream_url"])
    for name, value in changes.items():
        setattr(camera, name, value)
    await db.flush()
    return to_dict(camera)


@router.delete("/{camera_id}", status_code=204)
async def delete_camera(camera_id: str, db: AsyncSession = Depends(get_db)):
    camera = await find(camera_id, db)
    await stream_manager.remove_camera(camera_id)
    await db.delete(camera)


@router.post("/{camera_id}/start")
async def start_camera(camera_id: str, db: AsyncSession = Depends(get_db)):
    camera = await find(camera_id, db)
    if not stream_manager.is_initialized:
        raise HTTPException(503, "The AI models are not loaded. Check the server log.")
    others = [c for c in stream_manager.get_stream_status() if c != camera_id and live_status(c) == "online"]
    if len(others) >= settings.streaming.max_cameras:
        raise HTTPException(409, f"Only {settings.streaming.max_cameras} cameras can run at once.")
    await stream_manager.add_camera(CameraConfig(
        camera_id=camera.id,
        name=camera.name,
        stream_url=camera.stream_url,
        tracking_enabled=camera.tracking_enabled,
        pose_enabled=camera.pose_enabled,
        zones=[
            {"id": z.id, "name": z.name, "zone_type": z.zone_type.value, "polygon": z.polygon,
             "is_active": z.is_active, "alert_on_entry": z.alert_on_entry}
            for z in camera.zones
        ],
    ))
    return {"camera_id": camera_id, "status": live_status(camera_id)}


@router.post("/{camera_id}/stop")
async def stop_camera(camera_id: str, db: AsyncSession = Depends(get_db)):
    await find(camera_id, db)
    await stream_manager.remove_camera(camera_id)
    return {"camera_id": camera_id, "status": "offline"}


@router.get("/{camera_id}/status")
async def camera_status(camera_id: str, db: AsyncSession = Depends(get_db)):
    await find(camera_id, db)
    stream = stream_manager.get_stream_status().get(camera_id, {})
    return {"camera_id": camera_id, "status": live_status(camera_id), "fps": stream.get("fps", 0.0),
            "error": stream.get("error")}


@router.get("/{camera_id}/heatmap")
async def camera_heatmap(camera_id: str, db: AsyncSession = Depends(get_db)):
    await find(camera_id, db)
    image = stream_manager.get_heatmap(camera_id)
    if image is None:
        return {"camera_id": camera_id, "image": None}
    return {"camera_id": camera_id, "image": base64.b64encode(cv2.imencode(".jpg", image)[1]).decode()}


@router.post("/{camera_id}/upload-video")
async def upload_video(camera_id: str, file: UploadFile, db: AsyncSession = Depends(get_db)):
    camera = await find(camera_id, db)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in VIDEO_TYPES:
        raise HTTPException(415, f"Use one of these video types: {', '.join(sorted(VIDEO_TYPES))}")
    path = settings.upload_dir.resolve() / f"{uuid.uuid4().hex}{suffix}"
    size, limit = 0, settings.max_upload_mb * CHUNK
    try:
        with path.open("wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"The video is larger than {settings.max_upload_mb} MB.")
                out.write(chunk)
        video = cv2.VideoCapture(str(path))
        readable = video.isOpened() and video.read()[0]
        video.release()
        if not readable:
            raise HTTPException(422, "This file can't be read as a video.")
    except HTTPException:
        path.unlink(missing_ok=True)
        raise
    camera.stream_url = str(path)
    await db.flush()
    return {"camera_id": camera_id, "size_mb": round(size / CHUNK, 1)}
