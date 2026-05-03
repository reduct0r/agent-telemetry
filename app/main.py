from __future__ import annotations

import json
import os
import random
import time
import uuid
from dataclasses import dataclass
from typing import List, Tuple

import requests
from fastapi import BackgroundTasks, FastAPI
from pydantic import BaseModel

from .ros_bridge import ROS_BRIDGE


class MissionRequest(BaseModel):
    lat1: float
    lon1: float
    lat2: float
    lon2: float
    sender: str | None = None


class MissionResponse(BaseModel):
    mission_id: str


@dataclass
class SegmentConfig:
    max_size: int


app = FastAPI(title="Agent API", version="0.1.0")

TRANSPORT_BASE_URL = os.getenv("TRANSPORT_BASE_URL", "http://localhost:8001")
SEGMENT_CONFIG = SegmentConfig(
    max_size=int(os.getenv("SEGMENT_SIZE", "120")),
)


@app.post("/mission", response_model=MissionResponse)
def start_mission(request: MissionRequest, background_tasks: BackgroundTasks) -> MissionResponse:
    mission_id = str(uuid.uuid4())
    background_tasks.add_task(run_mission, request, mission_id)
    return MissionResponse(mission_id=mission_id)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.on_event("startup")
def startup() -> None:
    ROS_BRIDGE.start()


@app.on_event("shutdown")
def shutdown() -> None:
    ROS_BRIDGE.shutdown()


def run_mission(request: MissionRequest, mission_id: str) -> None:

    path = generate_path(request, points=30)
    memory_left = 100.0
    height = random.uniform(50.0, 120.0)

    for index, (lat, lon) in enumerate(path, start=1):
        payload = {
            "position": {"lat": lat, "lon": lon},
            "height": round(height, 2),
            "memory_left": round(max(memory_left, 0.0), 2),
        }
        ROS_BRIDGE.publish(payload)
        payload_json = json.dumps(payload, separators=(",", ":"))
        message_id = f"{mission_id}-{index}"

        segments = segment_payload(payload_json, message_id, SEGMENT_CONFIG.max_size)
        send_segments(segments)

        memory_left -= 100.0 / max(len(path), 1)
        height += random.uniform(-1.0, 1.5)
        time.sleep(random.uniform(2.0, 5.0))


def generate_path(request: MissionRequest, points: int) -> List[Tuple[float, float]]:
    lat_min = min(request.lat1, request.lat2)
    lat_max = max(request.lat1, request.lat2)
    lon_min = min(request.lon1, request.lon2)
    lon_max = max(request.lon1, request.lon2)

    if points <= 1:
        return [(lat_min, lon_min)]

    path: List[Tuple[float, float]] = []
    for step in range(points):
        t = step / (points - 1)
        lat = lat_min + (lat_max - lat_min) * t
        lon = lon_min + (lon_max - lon_min) * (1 - t)
        jitter_lat = random.uniform(-0.0005, 0.0005)
        jitter_lon = random.uniform(-0.0005, 0.0005)
        path.append((lat + jitter_lat, lon + jitter_lon))

    return path


def segment_payload(payload_json: str, message_id: str, max_size: int) -> List[dict]:
    chunks = [payload_json[i : i + max_size] for i in range(0, len(payload_json), max_size)]
    total = max(len(chunks), 1)
    return [
        {
            "timestamp": message_id,
            "total_segments": total,
            "segment_number": index + 1,
            "payload": chunk,
        }
        for index, chunk in enumerate(chunks)
    ]


def send_segments(segments: List[dict]) -> None:

    try:
        requests.post(
            f"{TRANSPORT_BASE_URL}/api/segments",
            json=segments,
            timeout=5,
        )
    except Exception:
        return


