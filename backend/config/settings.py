"""
NeuroVision AI - Configuration Management
Centralized settings with environment variable support
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", populate_by_name=True, extra="ignore")


class DatabaseSettings(EnvSettings):
    url: str = Field(default="sqlite+aiosqlite:///./data/neurovision.db", alias="DATABASE_URL")


class AISettings(EnvSettings):
    # Model paths
    models_dir: Path = Field(default=Path("models"), alias="MODELS_DIR")
    yolo_model: str = Field(default="yolo11n.pt", alias="YOLO_MODEL")
    pose_model: str = Field(default="yolo11n-pose.pt", alias="POSE_MODEL")

    # Inference
    device: str = Field(default="cuda", alias="AI_DEVICE")
    half_precision: bool = Field(default=True, alias="AI_HALF_PRECISION")
    confidence_threshold: float = Field(default=0.45, alias="CONF_THRESHOLD")
    iou_threshold: float = Field(default=0.45, alias="IOU_THRESHOLD")

    # Tracking
    track_max_age: int = Field(default=30, alias="TRACK_MAX_AGE")
    track_min_hits: int = Field(default=3, alias="TRACK_MIN_HITS")
    track_iou_threshold: float = Field(default=0.3, alias="TRACK_IOU_THRESHOLD")

    # Trajectory
    trajectory_history_frames: int = Field(default=30, alias="TRAJ_HISTORY")
    trajectory_predict_frames: int = Field(default=15, alias="TRAJ_PREDICT")

    # Anomaly
    anomaly_threshold: float = Field(default=0.75, alias="ANOMALY_THRESHOLD")

    @field_validator("device")
    @classmethod
    def validate_device(cls, v: str) -> str:
        if v != "cuda":
            return v
        try:
            import torch
        except ImportError:
            return "cpu"
        return "cuda" if torch.cuda.is_available() else "cpu"


class StreamingSettings(EnvSettings):
    max_cameras: int = Field(default=16, alias="MAX_CAMERAS")
    frame_width: int = Field(default=1280, alias="FRAME_WIDTH")
    frame_height: int = Field(default=720, alias="FRAME_HEIGHT")
    target_fps: int = Field(default=25, alias="TARGET_FPS")
    jpeg_quality: int = Field(default=85, alias="JPEG_QUALITY")
    buffer_size: int = Field(default=10, alias="STREAM_BUFFER_SIZE")
    reconnect_delay: float = Field(default=2.0, alias="RECONNECT_DELAY")
    max_reconnect_attempts: int = Field(default=5, alias="MAX_RECONNECT")


class AlertSettings(EnvSettings):
    # Zone violation
    zone_alert_cooldown: int = Field(default=30, alias="ZONE_COOLDOWN")

    # Crowd
    crowd_density_threshold: float = Field(default=0.7, alias="CROWD_THRESHOLD")
    max_persons_threshold: int = Field(default=50, alias="MAX_PERSONS")

    # Loitering
    loiter_time_threshold: int = Field(default=60, alias="LOITER_TIME")

    # Abandoned object
    abandoned_time_threshold: int = Field(default=30, alias="ABANDONED_TIME")

    # Webhook
    webhook_url: Optional[str] = Field(default=None, alias="ALERT_WEBHOOK_URL")
    webhook_timeout: float = Field(default=5.0, alias="WEBHOOK_TIMEOUT")


class Settings(EnvSettings):
    # App
    app_name: str = "NeuroVision AI"
    app_version: str = "1.0.0"
    debug: bool = Field(default=False, alias="DEBUG")
    environment: str = Field(default="production", alias="ENVIRONMENT")

    # CORS
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:5173"],
        alias="CORS_ORIGINS"
    )

    # Subconfigs
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    ai: AISettings = Field(default_factory=AISettings)
    streaming: StreamingSettings = Field(default_factory=StreamingSettings)
    alerts: AlertSettings = Field(default_factory=AlertSettings)

    # Storage
    upload_dir: Path = Field(default=Path("data/uploads"), alias="UPLOAD_DIR")
    max_upload_mb: int = Field(default=500, alias="MAX_UPLOAD_MB")

    def ensure_dirs(self) -> None:
        """Create necessary directories if they don't exist."""
        for d in [self.upload_dir, self.ai.models_dir]:
            d.mkdir(parents=True, exist_ok=True)


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
