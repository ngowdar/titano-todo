#!/usr/bin/env python3
"""Titano Todo API server.

Stores todos in a JSON file, serves a display-ready payload for the Titano,
and exposes management endpoints.
"""

import json
import os
import time
from pathlib import Path

from flask import Flask, jsonify, request, abort
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

DATA_FILE = Path(os.environ.get("TITANO_DATA", "todos.json"))
API_KEY = os.environ.get("TITANO_API_KEY", "titano-dev-key")

# Valid colors for display items
VALID_COLORS = {
    "green", "cyan", "orange", "yellow",
    "magenta", "red", "white", "blue"
}

# Weather cache
_weather_cache = {"data": None, "ts": 0}
WEATHER_TTL = 1800  # 30 min


def _load_todos() -> list:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text())
    return []


def _save_todos(todos: list):
    DATA_FILE.write_text(json.dumps(todos, indent=2))


def _next_id(todos: list) -> int:
    if not todos:
        return 1
    return max(t["id"] for t in todos) + 1


def _get_weather() -> dict | None:
    """Fetch weather for Chicago, cache it."""
    now = time.time()
    if _weather_cache["data"] and (now - _weather_cache["ts"]) < WEATHER_TTL:
        return _weather_cache["data"]
    try:
        import urllib.request
        url = "https://wttr.in/Chicago?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "titano-todo/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
        current = data["current_condition"][0]
        weather = {
            "temp_f": int(current["temp_F"]),
            "desc": current["weatherDesc"][0]["value"],
            "icon": _weather_icon(int(current["weatherCode"]))
        }
        _weather_cache["data"] = weather
        _weather_cache["ts"] = now
        return weather
    except Exception:
        return _weather_cache["data"]  # stale is better than nothing


def _weather_icon(code: int) -> str:
    """Map wttr.in weather code to a simple icon character."""
    if code in (113,):
        return "Clear"
    elif code in (116,):
        return "Partly Cloudy"
    elif code in (119, 122):
        return "Cloudy"
    elif code in (143, 248, 260):
        return "Fog"
    elif code in (176, 263, 266, 293, 296, 299, 302, 305, 308, 311, 314, 317, 353, 356, 359, 362, 365):
        return "Rain"
    elif code in (179, 182, 185, 227, 230, 320, 323, 326, 329, 332, 335, 338, 368, 371, 374, 377):
        return "Snow"
    elif code in (200, 386, 389, 392, 395):
        return "Storm"
    return "?"


def _require_key():
    key = request.headers.get("X-API-Key") or request.args.get("key")
    if key != API_KEY:
        abort(401, "Invalid API key")


# ── Display endpoint (polled by Titano) ──────────────────────────

@app.route("/api/display")
def display():
    """Returns the full display payload: header + todos."""
    _require_key()
    todos = _load_todos()
    weather = _get_weather()

    return jsonify({
        "header": {
            "weather": weather,
        },
        "todos": [
            {
                "id": t["id"],
                "text": t["text"],
                "done": t["done"],
                "color": t.get("color", "green"),
            }
            for t in todos
        ],
        "ts": int(time.time()),
    })


# ── Management endpoints ─────────────────────────────────────────

@app.route("/api/todos", methods=["GET"])
def list_todos():
    _require_key()
    return jsonify(_load_todos())


@app.route("/api/todos", methods=["POST"])
def add_todo():
    _require_key()
    data = request.get_json(force=True)
    text = data.get("text", "").strip()
    if not text:
        abort(400, "text required")
    color = data.get("color", "green")
    if color not in VALID_COLORS:
        color = "green"

    todos = _load_todos()
    todo = {
        "id": _next_id(todos),
        "text": text,
        "done": False,
        "color": color,
        "created": int(time.time()),
    }
    todos.append(todo)
    _save_todos(todos)
    return jsonify(todo), 201


@app.route("/api/todos/<int:todo_id>/toggle", methods=["POST"])
def toggle_todo(todo_id):
    _require_key()
    todos = _load_todos()
    for t in todos:
        if t["id"] == todo_id:
            t["done"] = not t["done"]
            _save_todos(todos)
            return jsonify(t)
    abort(404)


@app.route("/api/todos/<int:todo_id>", methods=["DELETE"])
def delete_todo(todo_id):
    _require_key()
    todos = _load_todos()
    todos = [t for t in todos if t["id"] != todo_id]
    _save_todos(todos)
    return jsonify({"ok": True})


@app.route("/api/todos/<int:todo_id>", methods=["PATCH"])
def update_todo(todo_id):
    """Update text, color, or done status of a todo."""
    _require_key()
    data = request.get_json(force=True)
    todos = _load_todos()
    for t in todos:
        if t["id"] == todo_id:
            if "text" in data:
                t["text"] = data["text"].strip()
            if "color" in data and data["color"] in VALID_COLORS:
                t["color"] = data["color"]
            if "done" in data:
                t["done"] = bool(data["done"])
            _save_todos(todos)
            return jsonify(t)
    abort(404)


@app.route("/api/todos/clear-done", methods=["POST"])
def clear_done():
    _require_key()
    todos = _load_todos()
    todos = [t for t in todos if not t["done"]]
    _save_todos(todos)
    return jsonify({"ok": True, "remaining": len(todos)})


@app.route("/api/todos/reorder", methods=["POST"])
def reorder():
    """Reorder todos by passing {"ids": [3, 1, 5, 2]}."""
    _require_key()
    data = request.get_json(force=True)
    id_order = data.get("ids", [])
    todos = _load_todos()
    by_id = {t["id"]: t for t in todos}
    reordered = [by_id[i] for i in id_order if i in by_id]
    # Append any not in the list
    seen = set(id_order)
    for t in todos:
        if t["id"] not in seen:
            reordered.append(t)
    _save_todos(reordered)
    return jsonify({"ok": True})


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=7844, debug=False)
