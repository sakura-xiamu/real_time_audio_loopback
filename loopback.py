"""实时音频回环：麦克风输入 → 扬声器输出。"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import sounddevice as sd

from recorder import RecorderConfig, RollingAudioWriter


@dataclass
class LoopbackConfig:
    input_device: int | None = None
    output_device: int | None = None
    samplerate: int | None = None
    blocksize: int = 1024
    channels: int = 1
    dtype: str = "float32"
    gain: float = 1.0
    record: RecorderConfig = field(default_factory=RecorderConfig)


@dataclass
class LoopbackState:
    running: bool = False
    error: str | None = None
    config: LoopbackConfig = field(default_factory=LoopbackConfig)


class AudioLoopback:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stream: sd.Stream | None = None
        self._recorder = RollingAudioWriter()
        self._actual_samplerate: int = 0
        self.state = LoopbackState()

    def _callback(
        self,
        indata: np.ndarray,
        outdata: np.ndarray,
        frames: int,
        time: Any,
        status: sd.CallbackFlags,
    ) -> None:
        if status:
            print(f"[loopback] {status}")
        gain = self.state.config.gain
        np.copyto(outdata, indata * gain)
        self._recorder.push(indata)

    def start(self, config: LoopbackConfig | None = None) -> None:
        with self._lock:
            if self.state.running:
                raise RuntimeError("回环已在运行中")

            if config is not None:
                self.state.config = config

            cfg = self.state.config
            self.state.error = None

            try:
                extra = sd.query_devices(cfg.input_device, "input")
                default_rate = int(extra["default_samplerate"])
                samplerate = cfg.samplerate or default_rate

                self._stream = sd.Stream(
                    device=(cfg.input_device, cfg.output_device),
                    samplerate=samplerate,
                    blocksize=cfg.blocksize,
                    channels=cfg.channels,
                    dtype=cfg.dtype,
                    callback=self._callback,
                )
                self._stream.start()
                self._actual_samplerate = samplerate
                self._recorder.start(
                    samplerate,
                    cfg.channels,
                    cfg.record,
                )
                self.state.running = True
            except Exception as exc:
                self.state.error = str(exc)
                self._cleanup_stream()
                raise

    def stop(self) -> None:
        with self._lock:
            self._cleanup_stream()
            self._recorder.stop()
            self.state.running = False

    def _cleanup_stream(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def get_status(self) -> dict[str, Any]:
        cfg = self.state.config
        record_status = self._recorder.get_status()
        return {
            "running": self.state.running,
            "error": self.state.error,
            "samplerate": self._actual_samplerate or None,
            "config": {
                "input_device": cfg.input_device,
                "output_device": cfg.output_device,
                "samplerate": cfg.samplerate,
                "blocksize": cfg.blocksize,
                "channels": cfg.channels,
                "gain": cfg.gain,
                "record": record_status["config"],
            },
            "record": record_status,
        }


def list_devices() -> dict[str, list[dict[str, Any]]]:
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()
    default_in, default_out = sd.default.device

    def hostapi_name(idx: int) -> str:
        return hostapis[idx]["name"] if 0 <= idx < len(hostapis) else "unknown"

    inputs: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []

    for i, dev in enumerate(devices):
        info = {
            "id": i,
            "name": dev["name"],
            "hostapi": hostapi_name(dev["hostapi"]),
            "channels": dev["max_input_channels"] or dev["max_output_channels"],
            "default_samplerate": int(dev["default_samplerate"]),
            "is_default": False,
        }
        if dev["max_input_channels"] > 0:
            item = {**info, "channels": dev["max_input_channels"]}
            if i == default_in:
                item["is_default"] = True
            inputs.append(item)
        if dev["max_output_channels"] > 0:
            item = {**info, "channels": dev["max_output_channels"]}
            if i == default_out:
                item["is_default"] = True
            outputs.append(item)

    return {"inputs": inputs, "outputs": outputs}
