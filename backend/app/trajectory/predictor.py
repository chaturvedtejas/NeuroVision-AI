"""
NeuroVision AI - Trajectory Prediction
Simple motion model.
Predicts future N positions from historical trajectory.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass
class TrajectoryPrediction:
    track_id: int
    camera_id: str
    historical: List[Tuple[float, float]]  # Past positions
    predicted: List[Tuple[float, float]]   # Predicted future positions
    predicted_zone: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "track_id": self.track_id,
            "camera_id": self.camera_id,
            "historical": [{"x": x, "y": y} for x, y in self.historical],
            "predicted": [{"x": x, "y": y} for x, y in self.predicted],
        }


# ─── Prediction Service ────────────────────────────────────────────────────────

class TrajectoryPredictor:
    """Extends each path with its recent speed, slowing down a little each step."""

    def __init__(self, history_frames: int = 30, predict_frames: int = 15):
        self.history_frames = history_frames
        self.predict_frames = predict_frames

    def predict(
        self,
        track_id: int,
        camera_id: str,
        trajectory: List[Tuple[float, float]],
    ) -> Optional[TrajectoryPrediction]:
        """Predict future positions from trajectory history."""
        if len(trajectory) < 4:
            return None

        # Use last N positions
        hist = trajectory[-self.history_frames:]

        predicted = self._predict_physics(hist)

        return TrajectoryPrediction(
            track_id=track_id,
            camera_id=camera_id,
            historical=hist,
            predicted=predicted,
        )

    def _predict_physics(
        self,
        trajectory: List[Tuple[float, float]],
    ) -> List[Tuple[float, float]]:
        """
        Linear extrapolation with velocity decay.
        """
        arr = np.array(trajectory)
        n = len(arr)

        if n < 2:
            return [trajectory[-1]] * self.predict_frames

        # Estimate velocity using exponential moving average
        alpha = 0.3
        vx, vy = 0.0, 0.0
        for i in range(1, n):
            dvx = arr[i][0] - arr[i-1][0]
            dvy = arr[i][1] - arr[i-1][1]
            vx = alpha * dvx + (1 - alpha) * vx
            vy = alpha * dvy + (1 - alpha) * vy

        # Acceleration (second-order)
        ax, ay = 0.0, 0.0
        if n >= 3:
            # Average acceleration
            accs_x = []
            accs_y = []
            for i in range(2, min(n, 6)):
                dvx1 = arr[i-1][0] - arr[i-2][0]
                dvx2 = arr[i][0] - arr[i-1][0]
                accs_x.append(dvx2 - dvx1)
                dvy1 = arr[i-1][1] - arr[i-2][1]
                dvy2 = arr[i][1] - arr[i-1][1]
                accs_y.append(dvy2 - dvy1)
            if accs_x:
                ax = np.mean(accs_x) * 0.1  # Dampen acceleration
                ay = np.mean(accs_y) * 0.1

        predictions = []
        last = arr[-1].copy()
        decay = 0.98  # Velocity decay factor

        for i in range(self.predict_frames):
            vx = vx * decay + ax
            vy = vy * decay + ay
            next_x = last[0] + vx
            next_y = last[1] + vy
            next_x = float(np.clip(next_x, 0.0, 1.0))
            next_y = float(np.clip(next_y, 0.0, 1.0))
            predictions.append((next_x, next_y))
            last = np.array([next_x, next_y])

        return predictions

    def predict_batch(
        self,
        tracks: List[Tuple[int, str, List[Tuple[float, float]]]],
    ) -> List[TrajectoryPrediction]:
        """Predict trajectories for multiple tracks."""
        results = []
        for track_id, camera_id, trajectory in tracks:
            pred = self.predict(track_id, camera_id, trajectory)
            if pred is not None:
                results.append(pred)
        return results
