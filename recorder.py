"""实时本地录音：环形缓冲 + 滑动窗口写入 WAV。"""

from __future__ import annotations

import threading
import time
import wave
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np


def _format_hms(dt: datetime) -> str:
    return dt.strftime("%H时%M分%S秒")


def segment_filename(window_seconds: float, end: datetime | None = None) -> str:
    """生成片段文件名：年月日_起始~结束.wav"""
    end = end or datetime.now()
    start = end - timedelta(seconds=window_seconds)
    if start.date() == end.date():
        date_part = end.strftime("%Y年%m月%d日")
        return f"{date_part}_{_format_hms(start)}~{_format_hms(end)}.wav"
    start_part = start.strftime("%Y年%m月%d日") + _format_hms(start)
    end_part = end.strftime("%Y年%m月%d日") + _format_hms(end)
    return f"{start_part}~{end_part}.wav"


@dataclass
class RecorderConfig:
    enabled: bool = True
    output_dir: str = ""
    buffer_seconds: float = 30.0
    window_seconds: float = 5.0


@dataclass
class RecorderState:
    active: bool = False
    samplerate: int = 0
    channels: int = 0
    segments_written: int = 0
    last_segment_path: str | None = None
    error: str | None = None
    config: RecorderConfig = field(default_factory=RecorderConfig)


class RollingAudioWriter:
    """保留最近 buffer_seconds 秒音频，每 window_seconds 秒写入一个 WAV 片段。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buf: np.ndarray | None = None
        self._capacity = 0
        self._pos = 0
        self._count = 0
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.state = RecorderState()

    def start(self, samplerate: int, channels: int, config: RecorderConfig | None = None) -> None:
        with self._lock:
            if self.state.active:
                return

            if config is not None:
                self.state.config = config

            cfg = self.state.config
            if not cfg.enabled:
                return

            self._stop.clear()
            self.state.samplerate = samplerate
            self.state.channels = channels
            self.state.segments_written = 0
            self.state.last_segment_path = None
            self.state.error = None

            capacity_frames = max(1, int(samplerate * cfg.buffer_seconds))
            self._capacity = capacity_frames
            self._buf = np.zeros((capacity_frames, channels), dtype=np.float32)
            self._pos = 0
            self._count = 0

            out = Path(cfg.output_dir)
            out.mkdir(parents=True, exist_ok=True)

            self._thread = threading.Thread(
                target=self._writer_loop,
                name="rolling-audio-writer",
                daemon=True,
            )
            self._thread.start()
            self.state.active = True

    def stop(self) -> None:
        with self._lock:
            if not self.state.active:
                return
            self._stop.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=self.state.config.window_seconds + 2.0)
        with self._lock:
            self._thread = None
            self._buf = None
            self.state.active = False

    def push(self, block: np.ndarray) -> None:
        if not self.state.active or self._buf is None:
            return
        data = np.asarray(block, dtype=np.float32)
        if data.ndim == 1:
            data = data.reshape(-1, 1)
        n = data.shape[0]
        if n == 0:
            return
        with self._lock:
            self._append(data)

    def _append(self, data: np.ndarray) -> None:
        assert self._buf is not None
        n = data.shape[0]
        end = self._pos + n
        if end <= self._capacity:
            self._buf[self._pos : end] = data
        else:
            first = self._capacity - self._pos
            self._buf[self._pos :] = data[:first]
            self._buf[: n - first] = data[first:]
        self._pos = (self._pos + n) % self._capacity
        self._count = min(self._count + n, self._capacity)

    def _get_last_frames(self, n_frames: int) -> np.ndarray | None:
        assert self._buf is not None
        available = min(self._count, self._capacity)
        n = min(n_frames, available)
        if n == 0:
            return None
        start = (self._pos - n) % self._capacity
        if start + n <= self._capacity:
            return self._buf[start : start + n].copy()
        part1 = self._buf[start:]
        part2 = self._buf[: n - len(part1)]
        return np.concatenate([part1, part2], axis=0)

    def _writer_loop(self) -> None:
        cfg = self.state.config
        window = cfg.window_seconds
        while not self._stop.wait(window):
            try:
                self._write_segment()
            except Exception as exc:
                self.state.error = str(exc)
                print(f"[recorder] {exc}")

    def _write_segment(self) -> None:
        cfg = self.state.config
        sr = self.state.samplerate
        ch = self.state.channels
        need = int(sr * cfg.window_seconds)
        with self._lock:
            chunk = self._get_last_frames(need)
        if chunk is None or len(chunk) < need:
            return

        out_dir = Path(cfg.output_dir)
        end_time = datetime.now()
        name = segment_filename(cfg.window_seconds, end_time)
        path = out_dir / name
        if path.exists():
            stem = path.stem
            name = f"{stem}_{end_time.strftime('%f')[:-3]}.wav"
            path = out_dir / name
        self._save_wav(path, chunk, sr, ch)
        self._prune_old_segments(out_dir, cfg)

        self.state.segments_written += 1
        self.state.last_segment_path = str(path.resolve())

    def _save_wav(self, path: Path, audio: np.ndarray, sr: int, ch: int) -> None:
        clipped = np.clip(audio, -1.0, 1.0)
        pcm = (clipped * 32767.0).astype(np.int16)
        if ch == 1:
            interleaved = pcm[:, 0]
        else:
            interleaved = pcm.reshape(-1)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(ch)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(interleaved.tobytes())

    def _prune_old_segments(self, out_dir: Path, cfg: RecorderConfig) -> None:
        max_files = max(1, int(cfg.buffer_seconds / cfg.window_seconds))
        files = sorted(
            out_dir.glob("*.wav"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in files[max_files:]:
            try:
                old.unlink()
            except OSError:
                pass

    def get_status(self) -> dict[str, Any]:
        cfg = self.state.config
        return {
            "active": self.state.active,
            "error": self.state.error,
            "segments_written": self.state.segments_written,
            "last_segment_path": self.state.last_segment_path,
            "config": {
                "enabled": cfg.enabled,
                "output_dir": cfg.output_dir,
                "buffer_seconds": cfg.buffer_seconds,
                "window_seconds": cfg.window_seconds,
            },
        }
