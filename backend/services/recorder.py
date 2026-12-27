"""Saves alerts, crowd counts and system load, so the Incidents and Analytics pages have data."""
import time

from api.websockets.events_ws import event_broadcaster
from app.alerts.engine import AlertEvent
from db.models import (
    Alert,
    AsyncSessionLocal,
    CrowdAnalytics,
    Incident,
    IncidentSeverity,
    IncidentType,
    SystemMetrics,
    iso,
)

CROWD_EVERY_SEC = 5
_last_crowd: dict[str, float] = {}

INCIDENT_TYPES = {
    "zone_intrusion": IncidentType.INTRUSION,
    "statistical_motion": IncidentType.ANOMALY,
    "fallen": IncidentType.FALLING,
}


async def save_alert(event: AlertEvent) -> None:
    """Store one incident with its alert, then tell every open dashboard."""
    async with AsyncSessionLocal() as db, db.begin():
        incident = Incident(
            camera_id=event.camera_id,
            incident_type=INCIDENT_TYPES.get(event.alert_type) or IncidentType(event.alert_type),
            severity=IncidentSeverity(event.severity),
            title=event.title,
            description=event.description,
            confidence_score=event.confidence,
            detection_data=event.metadata,
            track_ids=event.track_ids,
        )
        db.add(incident)
        await db.flush()
        db.add(Alert(incident_id=incident.id, camera_id=event.camera_id, alert_type=event.alert_type,
                     message=event.description, severity=incident.severity))
        await db.refresh(incident)
        saved = {"id": incident.id, "incident_type": incident.incident_type.value, "status": incident.status.value,
                 "created_at": iso(incident.created_at)}
    await event_broadcaster.emit("alert", event.to_dict())
    await event_broadcaster.emit("incident", {**event.to_dict(), **saved, "confidence_score": event.confidence})


async def save_crowd(result) -> None:
    now = time.monotonic()
    if now - _last_crowd.get(result.camera_id, -CROWD_EVERY_SEC) < CROWD_EVERY_SEC:
        return
    _last_crowd[result.camera_id] = now
    async with AsyncSessionLocal() as db, db.begin():
        db.add(CrowdAnalytics(
            camera_id=result.camera_id,
            frame_number=result.frame_number,
            person_count=result.person_count,
            avg_velocity=result.crowd_metrics["avg_velocity"],
            congestion_score=result.crowd_metrics["congestion_score"],
        ))


async def save_metrics(metrics: dict) -> None:
    async with AsyncSessionLocal() as db, db.begin():
        db.add(SystemMetrics(
            cpu_percent=metrics["cpu_percent"],
            memory_percent=metrics["memory_percent"],
            gpu_percent=metrics["gpu_percent"],
            gpu_memory_percent=metrics["gpu_memory_percent"],
            active_cameras=metrics["active_cameras"],
            total_fps=metrics["total_fps"],
        ))
