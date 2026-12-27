import os
import tempfile

import pytest

folder = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=f"sqlite+aiosqlite:///{folder}/test.db", UPLOAD_DIR=f"{folder}/uploads",
                  MODELS_DIR=f"{folder}/models", TARGET_FPS="60")


class FakeDetector:
    """Stands in for YOLO: one person stands in the middle, next to a bag."""

    def detect(self, frame, camera_id="", frame_number=0):
        from app.detection.detector import BoundingBox, DetectionFrame

        boxes = [BoundingBox(0.45, 0.3, 0.55, 0.7, 0.9, 0, "person"),
                 BoundingBox(0.6, 0.6, 0.65, 0.7, 0.8, 24, "backpack")]
        return DetectionFrame(camera_id, frame_number, 0.0, frame, boxes, 1.0, 30.0)


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from app.detection.detector import ObjectDetectionService
    from app.pose.estimator import PoseEstimator
    from main import app

    async def initialize(self):
        self._detector, self.is_ready = FakeDetector(), True

    monkeypatch.setattr(ObjectDetectionService, "initialize", initialize)
    monkeypatch.setattr(PoseEstimator, "load", lambda self: None)
    with TestClient(app) as test_client:
        yield test_client
