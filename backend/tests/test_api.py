import time

import cv2
import numpy as np
import pytest

API = "/api/v1"


@pytest.fixture
def camera(client):
    made = client.post(f"{API}/cameras", json={"name": "Door"}).json()
    yield made["id"]
    client.delete(f"{API}/cameras/{made['id']}")


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "clip.avi"
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 25, (160, 120))
    for i in range(60):
        out.write(np.full((120, 160, 3), i, np.uint8))
    out.release()
    return path


def wait_for(check, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if value := check():
            return value
        time.sleep(0.1)
    raise AssertionError("timed out")


def test_camera_create_update_delete(client):
    made = client.post(f"{API}/cameras", json={"name": "Gate", "stream_url": "rtsp://bob:secret@10.0.0.2/live"})
    assert made.status_code == 201
    assert "secret" not in made.text and made.json()["status"] == "offline"
    url = f"{API}/cameras/{made.json()['id']}"
    assert client.patch(url, json={"name": "Back gate"}).json()["name"] == "Back gate"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("source", ["/etc/passwd", "../main.py", "file:///etc/passwd", ""])
def test_server_files_are_not_accepted(client, source):
    assert client.post(f"{API}/cameras", json={"name": "x", "stream_url": source}).status_code == 422


def test_bad_uploads(client, camera):
    url = f"{API}/cameras/{camera}/upload-video"
    assert client.post(url, files={"file": ("../../evil.py", b"x")}).status_code == 415
    assert client.post(url, files={"file": ("fake.mp4", b"not a video")}).status_code == 422


def test_video_is_analysed_and_incident_is_saved(client, camera, video):
    zone = {"camera_id": camera, "name": "Vault", "polygon": [[0.3, 0.3], [0.7, 0.3], [0.7, 0.7], [0.3, 0.7]]}
    assert client.post(f"{API}/zones", json=zone).status_code == 201
    assert client.post(f"{API}/zones", json=zone).status_code == 409
    with video.open("rb") as file:
        sent = client.post(f"{API}/cameras/{camera}/upload-video", files={"file": ("clip.avi", file)})
    assert sent.status_code == 200

    with client.websocket_connect(f"/ws/stream/{camera}") as socket:
        assert client.post(f"{API}/cameras/{camera}/start").json()["status"] == "online"
        assert socket.receive_json()["type"] == "connected"
        frame = socket.receive_json()
    assert frame["type"] == "frame" and frame["person_count"] == 1 and frame["frame"]

    incidents = wait_for(lambda: client.get(f"{API}/incidents", params={"camera_id": camera}).json())
    assert incidents[0]["incident_type"] == "intrusion"
    assert "'Vault' at Door" in incidents[0]["description"]
    assert incidents[0]["created_at"].endswith("Z")
    assert len(client.get(f"{API}/alerts", params={"camera_id": camera}).json()) == 1
    assert client.get(f"{API}/analytics/crowd/{camera}").json()[0]["person_count"] == 1
    assert client.get(f"{API}/cameras/{camera}/heatmap").json()["image"]
    # An uploaded video plays once and then stops.
    wait_for(lambda: client.get(f"{API}/cameras/{camera}/status").json()["status"] == "offline")

    client.post(f"{API}/incidents/{incidents[0]['id']}/acknowledge", json={"resolved_by": "me"})
    assert client.get(f"{API}/incidents/{incidents[0]['id']}").json()["status"] == "resolved"


def test_zone_needs_a_real_shape(client, camera):
    for polygon in ([[0, 0], [1, 1]], [[0, 0], [1, 1], [5, 0]], [[0], [1], [1]]):
        reply = client.post(f"{API}/zones", json={"camera_id": camera, "name": "z", "polygon": polygon})
        assert reply.status_code == 422


def test_settings_apply_at_once(client):
    from config.settings import settings

    values = client.get(f"{API}/system/settings").json()
    assert client.put(f"{API}/system/settings", json={**values, "loiter_time": 7}).status_code == 200
    assert settings.alerts.loiter_time_threshold == 7
    assert client.put(f"{API}/system/settings", json={**values, "loiter_time": -1}).status_code == 422
    client.put(f"{API}/system/settings", json=values)


@pytest.mark.parametrize("path", ["system/status", "system/info", "analytics/live/summary", "incidents/stats/summary",
                                  "analytics/incidents/timeline", "analytics/system/metrics",
                                  "analytics/detections/heatmap"])
def test_read_only_pages(client, path):
    assert client.get(f"{API}/{path}").status_code == 200
