"""NeuroVision AI — Zones Route"""
import uuid
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.streaming.manager import stream_manager
from db.models import Camera, Zone, ZoneType, get_db

router = APIRouter()
Share = Annotated[float, Field(ge=0, le=1)]  # part of the picture width or height

class ZoneCreate(BaseModel):
    camera_id: str
    name: str
    zone_type: ZoneType = ZoneType.RESTRICTED
    polygon: List[Annotated[List[Share], Field(min_length=2, max_length=2)]] = Field(min_length=3)
    color: str = Field(default="#FF0000", pattern="^#[0-9A-Fa-f]{6}$")
    alert_on_entry: bool = True
    alert_on_exit: bool = False
    max_persons: Optional[int] = None

async def refresh_running_camera(camera_id: str, db: AsyncSession) -> None:
    zones = (await db.execute(select(Zone).where(Zone.camera_id == camera_id))).scalars()
    stream_manager.set_zones(camera_id, [
        {"id": z.id, "name": z.name, "zone_type": z.zone_type.value, "polygon": z.polygon,
         "is_active": z.is_active, "alert_on_entry": z.alert_on_entry}
        for z in zones
    ])


@router.get("/{camera_id}")
async def list_zones(camera_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Zone).where(Zone.camera_id == camera_id))
    zones = result.scalars().all()
    return [
        {
            "id": z.id, "camera_id": z.camera_id, "name": z.name,
            "zone_type": z.zone_type.value, "polygon": z.polygon,
            "color": z.color, "is_active": z.is_active,
            "alert_on_entry": z.alert_on_entry,
        }
        for z in zones
    ]

@router.post("", status_code=201)
async def create_zone(body: ZoneCreate, db: AsyncSession = Depends(get_db)):
    if not await db.get(Camera, body.camera_id):
        raise HTTPException(status_code=404, detail="Camera not found")
    same_name = select(Zone.id).where(Zone.camera_id == body.camera_id, Zone.name == body.name)
    if (await db.execute(same_name)).first():
        raise HTTPException(status_code=409, detail="This camera already has a zone with that name")
    zone = Zone(
        id=str(uuid.uuid4()),
        camera_id=body.camera_id,
        name=body.name,
        zone_type=body.zone_type,
        polygon=body.polygon,
        color=body.color,
        alert_on_entry=body.alert_on_entry,
        alert_on_exit=body.alert_on_exit,
        max_persons=body.max_persons,
    )
    db.add(zone)
    await db.flush()
    await db.refresh(zone)
    await refresh_running_camera(body.camera_id, db)
    return {"id": zone.id, "name": zone.name, "zone_type": zone.zone_type.value}

@router.delete("/{zone_id}", status_code=204)
async def delete_zone(zone_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Zone).where(Zone.id == zone_id))
    zone = result.scalar_one_or_none()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    await db.delete(zone)
    await db.flush()
    await refresh_running_camera(zone.camera_id, db)
