# NeuroVision AI

Watches a webcam, a network camera or an uploaded video. It finds and follows people, describes what they do, and saves an incident when something needs attention.

![Live camera view with tracked people](docs/camera.png)

## What it does

| Part | How it works |
|---|---|
| Detection | YOLO11: people, vehicles, backpacks, handbags and suitcases |
| Tracking | Kalman filter and Hungarian matching (SORT), so each person and bag keeps a number |
| Pose | YOLO11-pose, 17 body points, on every third frame |
| Actions | Rules on speed, body size and pose: walking, running, fallen, fighting, loitering |
| Next position | Continues the recent path for 15 frames |
| Alerts | Restricted zones, abandoned bags, unusual speed, crowding, falls and fights |
| Dashboard | Live video, incident list, charts and settings in React |

![Dashboard](docs/dashboard.png)

## Run it

You need Python 3.10+ and Node 20+. No database setup is needed.

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example .env
uvicorn main:app --port 8000        # downloads the two YOLO models the first time
```

```bash
cd frontend
npm install
npm run dev                         # http://localhost:3000
```

Then add a camera. Use `0` for your webcam or an `rtsp://` address, or open the camera and press **Upload Video**.

With Docker and PostgreSQL: create a `.env` file with `DB_PASSWORD=...`, then run `docker compose up --build`.

## Add a restricted zone

Points go from 0 to 1 across the picture. There is no drawing tool yet, so use the API:

```bash
curl -X POST localhost:8000/api/v1/zones -H "Content-Type: application/json" \
  -d '{"camera_id": "YOUR_CAMERA_ID", "name": "Vault", "polygon": [[0.3,0.3],[0.7,0.3],[0.7,0.9],[0.3,0.9]]}'
```

## API

The full list is at `http://localhost:8000/api/docs`. The main parts are `/api/v1/cameras`, `/zones`, `/incidents`, `/alerts`, `/analytics` and `/system`. Live frames come over `/ws/stream/{camera_id}`, and alerts over `/ws/events`.

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest                              # no AI models needed
```

The tests use a stand-in for YOLO. The app was also run with the real models on a video: about 19 frames per second on a 4-core CPU for one camera.

## Limits

- **There is no login.** Keep it on your own computer or behind a proxy that has one.
- Actions come from hand-written rules. Their accuracy has not been measured, so do not rely on them for safety.
- A moving camera makes everyone look like they are moving.
- Track numbers are per camera. The same person on two cameras gets two numbers.
- The Docker setup and live RTSP cameras have not been tested.
- YOLO11 from Ultralytics has the AGPL-3.0 license. Check it before commercial use.
