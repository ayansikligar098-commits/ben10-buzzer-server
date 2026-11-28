"""Ben 10 Buzzer relay server.

One tiny job: when any phone taps the watch, it POSTs a buzz here; every
other phone polls GET /api/buzz/latest and buzzes when a new id appears.
SQLite, single table, no auth — the app is a friends-only toy.
"""
import os
import sqlite3
import threading
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "buzzer.db")
LOCK = threading.Lock()

app = FastAPI(title="ben10-buzzer-server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class DeviceIn(BaseModel):
    device_id: str


def _conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.execute(
        "CREATE TABLE IF NOT EXISTS buzzes "
        "(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT, ts REAL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS devices "
        "(device_id TEXT PRIMARY KEY, first_seen REAL)"
    )
    return c


@app.get("/health")
def health():
    return {"status": "ok", "service": "ben10-buzzer-server"}


@app.post("/api/register")
def register(body: DeviceIn):
    with LOCK:
        c = _conn()
        c.execute(
            "INSERT OR IGNORE INTO devices VALUES (?, ?)",
            (body.device_id, time.time()),
        )
        c.commit()
        count = c.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        c.close()
    return {"ok": True, "devices": count}


@app.post("/api/buzz")
def buzz(body: DeviceIn):
    now = time.time()
    with LOCK:
        c = _conn()
        cur = c.execute(
            "INSERT INTO buzzes (device_id, ts) VALUES (?, ?)", (body.device_id, now)
        )
        buzz_id = cur.lastrowid
        # Keep only the last 100 buzzes.
        c.execute("DELETE FROM buzzes WHERE id NOT IN (SELECT id FROM buzzes ORDER BY id DESC LIMIT 100)")
        c.commit()
        c.close()
    return {"ok": True, "id": buzz_id, "ts": int(now)}


@app.get("/api/buzz/latest")
def latest():
    with LOCK:
        c = _conn()
        row = c.execute(
            "SELECT id, ts FROM buzzes ORDER BY id DESC LIMIT 1"
        ).fetchone()
        c.close()
    if row is None:
        return {"id": 0, "ts": 0}
    return {"id": row[0], "ts": int(row[1])}
