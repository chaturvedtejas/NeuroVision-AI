import pytest

from app.action.recognizer import ActionRecognitionService
from app.anomaly.detector import AbandonedObjectDetector, ZoneIntrusionDetector
from app.detection.detector import BoundingBox, DetectionFrame
from app.tracking.tracker import MultiCameraTracker, SORTTracker, TrackState
from app.trajectory.predictor import TrajectoryPredictor


def box(x, name="person"):
    return BoundingBox(x, 0.4, x + 0.1, 0.8, 0.9, 0 if name == "person" else 24, name)


def test_moving_person_keeps_one_id():
    tracker = SORTTracker()
    ids = {b.track_id for i in range(30) for b in tracker.update([box(0.1 + i * 0.01)])}
    assert ids == {1}


def test_a_second_camera_does_not_restart_ids():
    first = SORTTracker()
    first.update([box(0.1)])
    SORTTracker()
    ids = [b.track_id for b in first.update([box(0.1), box(0.7)])]
    assert sorted(ids) == [1, 2]


def test_person_and_bag_never_swap_tracks():
    tracker = SORTTracker()
    tracker.update([box(0.4)])
    tracked = tracker.update([box(0.4, "backpack")])
    assert [(b.class_name, b.track_id) for b in tracked] == [("backpack", 2)]


def test_bag_left_alone_is_reported():
    tracker, detector = MultiCameraTracker(), AbandonedObjectDetector()

    def look(boxes, at):
        tracker.update("cam", DetectionFrame("cam", 0, 0, None, boxes))
        tracks = tracker.get_active_tracks("cam")
        bags = [t for t in tracks if t.class_name == "backpack"]
        people = [t for t in tracks if t.class_name == "person" and t.bbox.center[0] < 0.5 and at < 5]
        return detector.update("cam", bags, people, at)

    for second in range(5):
        assert look([box(0.4, "backpack"), box(0.35)], second) == []
    assert look([box(0.4, "backpack")], 20) == []
    assert look([box(0.4, "backpack")], 60)[0]["class_name"] == "backpack"


@pytest.mark.parametrize("point,inside", [((0.5, 0.5), True), ((0.1, 0.5), False)])
def test_zone(point, inside):
    square = [(0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)]
    assert ZoneIntrusionDetector.point_in_polygon(point, square) is inside


def test_path_continues_in_the_same_direction():
    path = [(0.1 + i * 0.01, 0.5) for i in range(20)]
    predicted = TrajectoryPredictor().predict(1, "cam", path).predicted
    assert len(predicted) == 15
    assert 0.35 < predicted[-1][0] < 0.45 and predicted[-1][1] == pytest.approx(0.5)


@pytest.mark.parametrize("step,action", [(0.0, "standing"), (0.004, "walking"), (0.04, "running")])
def test_action_depends_on_speed_and_body_size(monkeypatch, step, action):
    clock = [100.0]
    monkeypatch.setattr("app.action.recognizer.time.time", lambda: clock[0])
    service, prediction = ActionRecognitionService(), None
    for i in range(20):
        clock[0] += 0.04
        person = box(0.05 + i * step)  # 0.4 of the picture tall
        track = TrackState(1, "cam", "person", person, [person.center], i, i, clock[0])
        prediction = (service.update("cam", [track], []) or [prediction])[0]
    assert prediction.action.value == action
