# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""!
@brief Live ADS-B acquisition using an exclusively leased SDR source.
"""

from collections.abc import Callable
from uuid import uuid4

from sdrforge.adsb.acquisition import AdsbIqAcquisition
from sdrforge.adsb.snapshot import AdsbSnapshot, AdsbSnapshotPublisher
from sdrforge.adsb.snapshot_store import AdsbSnapshotStore
from sdrforge.interfaces.sdr_source_if import SdrSourceIf


class LiveAdsbReceiver:
    """! @brief Single-threaded receiver controlled by the acquisition owner.

    The caller must hold the exclusive source lease throughout the lifecycle.
    """

    def __init__(
        self,
        source: SdrSourceIf,
        *,
        sample_rate_hz: int = 2_000_000,
        gain_db: float | None = None,
        on_snapshot: Callable[[AdsbSnapshot], object] | None = None,
    ) -> None:
        """!
        @brief Configure the receiver without opening hardware.
        @param self The current instance.
        @param source Exclusively leased SDR source.
        @param sample_rate_hz IQ sampling rate.
        @param gain_db Optional manual tuner gain.
        @param on_snapshot Optional owner-thread snapshot consumer.
        """
        self._source = source
        self._rate = sample_rate_hz
        self._gain = gain_db
        self._on_snapshot = on_snapshot
        self.snapshots = AdsbSnapshotStore()
        self._publisher = AdsbSnapshotPublisher(uuid4().hex)
        self._last_iq_time = 0.0
        self._next_snapshot = 0.0
        self.acquisition = AdsbIqAcquisition(sample_rate_hz)
        self.running = False
        self.hardware_released = True

    def start(self) -> None:
        """!
        @brief Open and configure the leased source.
        @param self The current instance.
        """
        if self.running:
            return
        if not self.hardware_released:
            raise RuntimeError("Previous hardware release is unconfirmed")
        self.hardware_released = False
        self.acquisition = AdsbIqAcquisition(self._rate)
        self._publisher = AdsbSnapshotPublisher(uuid4().hex)
        self._last_iq_time = 0.0
        self._next_snapshot = 0.0
        try:
            self._source.open()
            self._source.set_sample_rate(self._rate)
            self._source.set_center_frequency(1_090_000_000)
            self._source.set_gain(self._gain)
            self._source.start()
        except Exception:
            self.close()
            raise
        self.running = True
        try:
            self._publish(0.0)
        except Exception:
            self.close()
            raise

    def read_once(self) -> int:
        """!
        @brief Read and process one IQ block, closing on acquisition failure.
        @param self The current instance.
        @return Number of candidate frames processed.
        """
        if not self.running:
            raise RuntimeError("ADS-B receiver is not running")
        try:
            block = self._source.read_iq()
            now = block.timestamp_ns / 1e9
            self._last_iq_time = max(self._last_iq_time, now)
            count = self.acquisition.feed(block)
            if now >= self._next_snapshot:
                self._publish(now)
            return count
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """!
        @brief Release hardware and discard pending IQ.
        @param self The current instance.
        """
        was_running = self.running
        self.running = False
        self.acquisition.reset()
        if self.hardware_released:
            return
        try:
            self._source.close()
            self.hardware_released = (
                getattr(self._source, "hardware_released", False) is True
                and not self._source.is_connected()
            )
        finally:
            if was_running:
                self._publish(self._last_iq_time)

    def _publish(self, now: float) -> None:
        snapshot = self._publisher.capture(
            self.acquisition, now=now, running=self.running
        )
        self.snapshots.publish(snapshot)
        if self._on_snapshot is not None:
            self._on_snapshot(snapshot)
        self._next_snapshot = now + 1.0
