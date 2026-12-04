# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""!
@brief Convert raw SDR IQ blocks into tracked ADS-B frames.
"""

import time
from collections.abc import Callable

import numpy as np

from sdrforge.adsb.iq_stream import StreamingAdsbDemodulator
from sdrforge.adsb.receiver_session import AdsbReceiverSession
from sdrforge.adsb.tracker import Aircraft
from sdrforge.models.iq import IqBlock, IqSampleFormat


class AdsbIqAcquisition:
    """! @brief Bridge contiguous raw IQ blocks to the frame session."""

    def __init__(self, sample_rate_hz: int = 2_000_000) -> None:
        """!
        @brief Initialize streaming acquisition.
        @param self The current instance.
        @param sample_rate_hz IQ sample rate in hertz.
        """
        self._rate = sample_rate_hz
        self._stream = StreamingAdsbDemodulator(sample_rate_hz)
        self.session = AdsbReceiverSession()
        self.samples_processed = 0
        self.processing_seconds = 0.0
        self.discontinuities = 0
        self._previous_sequence: int | None = None

    def reset(self) -> None:
        """!
        @brief Discard pending IQ after a discontinuity.
        @param self The current instance.
        """
        self._stream.reset()
        self._previous_sequence = None

    def feed(
        self, block: IqBlock, *, on_aircraft: Callable[[Aircraft], object] | None = None
    ) -> int:
        """!
        @brief Decode a contiguous unsigned-byte IQ block.
        @param self The current instance.
        @param block Raw IQ block; caller must reset after any sample loss.
        @param on_aircraft Optional callback for decoded aircraft updates.
        @return Number of candidate frames delivered to the session.
        """
        if (
            block.sample_rate_hz != self._rate
            or block.center_frequency_hz != 1_090_000_000
            or block.sample_format != IqSampleFormat.U8_INTERLEAVED
            or len(block.samples) % 2
        ):
            self.reset()
            raise ValueError("Invalid ADS-B IQ block configuration")
        if (
            block.sequence is not None
            and self._previous_sequence is not None
            and block.sequence != self._previous_sequence + 1
        ):
            self.reset()
            self.discontinuities += 1
        self._previous_sequence = block.sequence
        start = time.perf_counter()
        pairs = np.frombuffer(block.samples, dtype=np.uint8).astype(np.float32)
        pairs = (pairs - 127.5) / 128.0
        iq = pairs[::2] + 1j * pairs[1::2]
        frames = self._stream.feed_measurements(iq)
        for frame in frames:
            aircraft = self.session.accept(
                frame.raw, block.timestamp_ns / 1e9, signal_dbfs=frame.signal_dbfs
            )
            if aircraft is not None and on_aircraft is not None:
                on_aircraft(aircraft)
        self.samples_processed += len(iq)
        self.processing_seconds += time.perf_counter() - start
        return len(frames)

    def metrics(self) -> dict[str, int | float]:
        """!
        @brief Return cumulative processing metrics for this acquisition.
        @param self The current instance.
        @return Sample throughput, processing utilization and discontinuities.
        """
        duration = self.samples_processed / self._rate
        checked = self.session.frames_valid + self.session.crc_failures
        return {
            "samples_processed": self.samples_processed,
            "sample_rate": self._rate,
            "processing_seconds": self.processing_seconds,
            "signal_seconds": duration,
            "samples_per_second": self.samples_processed / self.processing_seconds
            if self.processing_seconds
            else 0.0,
            "utilization": self.processing_seconds / duration if duration else 0.0,
            "crc_success_rate": self.session.frames_valid / checked if checked else 0.0,
            "discontinuities": self.discontinuities,
        }
