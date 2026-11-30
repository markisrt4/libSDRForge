# SPDX-License-Identifier: MIT
"""! @brief Bounded asynchronous IQ recording."""

from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path
from typing import cast

from sdrforge.models.iq import IqBlock


class IqCapture:
    """! @brief Record bounded IQ samples without blocking acquisition."""

    def __init__(self, directory: Path) -> None:
        """! @brief Initialize controller state and resources.
        @param self Instance.
        @param directory Capture output directory.
        """
        self.directory = directory
        self._lock = threading.Lock()
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=64)
        self._active = False
        self._status: dict[str, object] = {"state": "idle"}
        self._remaining = 0
        self._deadline = 0.0
        self._thread: threading.Thread | None = None

    def start(
        self,
        duration_seconds: int,
        filename: str,
        *,
        frequency_hz: int,
        sample_rate_hz: int,
        gain_db: float | None,
    ) -> dict[str, object]:
        """! @brief Start the capture or acquisition worker.
        @param self Instance.
        @param duration_seconds Requested recording duration in seconds.
        @param filename Simple IQ output filename.
        @param frequency_hz Center or initial tuning frequency in Hz.
        @param sample_rate_hz Acquisition sample rate in Hz.
        @param gain_db RF gain in dB, or None for automatic gain.
        @return Requested result or process exit status.
        """
        if type(duration_seconds) is not int or not 1 <= duration_seconds <= 120:
            raise ValueError("duration_seconds must be an integer from 1 to 120")
        if (
            not filename.endswith(".iq")
            or Path(filename).name != filename
            or filename in (".iq", "..iq")
        ):
            raise ValueError("filename must be a simple .iq filename")
        with self._lock:
            if self._active or (self._thread is not None and self._thread.is_alive()):
                raise RuntimeError("IQ capture already active")
            self.directory.mkdir(parents=True, exist_ok=True)
            path = self.directory / filename
            if path.exists() or path.with_suffix(".json").exists():
                raise ValueError("capture file already exists")
            self._queue = queue.Queue(maxsize=64)
            self._remaining = duration_seconds * sample_rate_hz
            self._deadline = time.monotonic() + duration_seconds + max(10, duration_seconds // 2)
            self._status = {
                "state": "capturing",
                "filename": str(path),
                "metadata_filename": str(path.with_suffix(".json")),
                "duration_seconds": duration_seconds,
                "frequency_hz": frequency_hz,
                "sample_rate_hz": sample_rate_hz,
                "gain_db": gain_db,
                "format": "u8_interleaved_iq",
                "samples_written": 0,
                "dropped_blocks": 0,
                "started_at_ns": time.time_ns(),
                "complete": False,
            }
            self._active = True
            self._thread = threading.Thread(
                target=self._write,
                args=(path,),
                daemon=True,
                name="sdrforge-iq-capture",
            )
            self._thread.start()
            return dict(self._status)

    def observe(self, block: IqBlock) -> None:
        """! @brief Queue samples from the current acquisition block.
        @param self Instance.
        @param block Acquired IQ sample block.
        """
        with self._lock:
            if not self._active:
                return
            if (
                block.center_frequency_hz != self._status["frequency_hz"]
                or block.sample_rate_hz != self._status["sample_rate_hz"]
            ):
                self._finish_locked("frequency_changed")
                return
            count = min(len(block.samples) // 2, self._remaining)
            if count:
                try:
                    self._queue.put_nowait(block.samples[: count * 2])
                except queue.Full:
                    self._status["dropped_blocks"] = cast(int, self._status["dropped_blocks"]) + 1
                self._remaining -= count
            if self._remaining <= 0:
                self._finish_locked("complete")

    def _finish_locked(self, reason: str) -> None:
        if self._active:
            self._active = False
            self._status["state"] = "finalizing"
            self._status["stop_reason"] = reason

    def stop(self) -> None:
        """! @brief Stop the active worker or capture.
        @param self Instance.
        """
        with self._lock:
            self._finish_locked("receiver_stopped")

    def cancel(self) -> dict[str, object]:
        """! @brief Cancel the current capture.
        @param self Instance.
        @return Requested result or process exit status.
        """
        with self._lock:
            self._finish_locked("cancelled")
            return dict(self._status)

    def status(self) -> dict[str, object]:
        """! @brief Return a snapshot of capture state.
        @param self Instance.
        @return Requested result or process exit status.
        """
        with self._lock:
            return dict(self._status)

    def _write(self, path: Path) -> None:
        try:
            with path.open("xb") as output:
                while True:
                    try:
                        samples = self._queue.get(timeout=0.1)
                    except queue.Empty:
                        with self._lock:
                            if self._active and time.monotonic() >= self._deadline:
                                self._finish_locked("timeout")
                            if not self._active and self._queue.empty():
                                break
                        continue
                    output.write(samples)
                    with self._lock:
                        self._status["samples_written"] = (
                            cast(int, self._status["samples_written"]) + len(samples) // 2
                        )
            with self._lock:
                self._status["complete"] = (
                    self._status.get("stop_reason") == "complete"
                    and self._status["dropped_blocks"] == 0
                )
                self._status["state"] = "complete" if self._status["complete"] else "incomplete"
                self._status["finished_at_ns"] = time.time_ns()
                metadata = dict(self._status)
            path.with_suffix(".json").write_text(json.dumps(metadata, indent=2) + "\n")
        except OSError as exc:
            with self._lock:
                self._active = False
                self._status["state"] = "error"
                self._status["error"] = str(exc)
