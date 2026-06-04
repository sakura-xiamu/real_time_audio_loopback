"""Web 控制面板：启动/停止实时音频回环。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from folder_picker import pick_folder
from loopback import AudioLoopback, LoopbackConfig, list_devices
from recorder import RecorderConfig

app = Flask(__name__, static_folder="static")
loopback = AudioLoopback()


@app.route("/")
def index() -> object:
    return send_from_directory("static", "index.html")


@app.route("/api/devices")
def api_devices() -> object:
    return jsonify(list_devices())


@app.route("/api/status")
def api_status() -> object:
    return jsonify(loopback.get_status())


@app.route("/api/pick-folder", methods=["POST"])
def api_pick_folder() -> object:
    data = request.get_json(silent=True) or {}
    initial = (data.get("initial_dir") or "").strip() or None
    try:
        path = pick_folder(initial)
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500

    if not path:
        return jsonify({"ok": True, "cancelled": True})
    return jsonify({"ok": True, "path": os.path.abspath(path)})


@app.route("/api/start", methods=["POST"])
def api_start() -> object:
    data = request.get_json(silent=True) or {}

    def parse_device(key: str) -> int | None:
        val = data.get(key)
        if val is None or val == "":
            return None
        return int(val)

    samplerate = data.get("samplerate")
    record_data = data.get("record") or {}
    output_dir = str(record_data.get("output_dir", "")).strip()
    record_enabled = bool(record_data.get("enabled", True))
    if record_enabled and not output_dir:
        return jsonify({"ok": False, "error": "请先选择录音保存文件夹"}), 400
    if record_enabled:
        try:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return jsonify({"ok": False, "error": f"无法创建保存目录：{exc}"}), 400

    record = RecorderConfig(
        enabled=record_enabled,
        output_dir=output_dir,
        buffer_seconds=float(record_data.get("buffer_seconds", 30)),
        window_seconds=float(record_data.get("window_seconds", 5)),
    )
    config = LoopbackConfig(
        input_device=parse_device("input_device"),
        output_device=parse_device("output_device"),
        samplerate=int(samplerate) if samplerate else None,
        blocksize=int(data.get("blocksize", 1024)),
        channels=int(data.get("channels", 1)),
        gain=float(data.get("gain", 1.0)),
        record=record,
    )

    try:
        loopback.start(config)
        return jsonify({"ok": True, **loopback.get_status()})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.route("/api/stop", methods=["POST"])
def api_stop() -> object:
    loopback.stop()
    return jsonify({"ok": True, **loopback.get_status()})


def main() -> None:
    parser = argparse.ArgumentParser(description="实时音频回环 Web 示例")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    print(f"打开浏览器访问: http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)


if __name__ == "__main__":
    main()
