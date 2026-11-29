"""!
@brief Auxiliary-only NOAA RF IQ -> NFM -> 16 kHz mono PCM bridge.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import signal

from sdrforge.receivers.nbfm_mono_demodulator import NbfmMonoDemodulator


class NoaaPcmResampler:
    """! @brief Stateful 48 kHz to 16 kHz mono PCM conversion."""

    def __init__(self) -> None:
        """! @brief Initialize filter history and decimation phase.
        @param self Instance.
        """
        self._fir = signal.firwin(97, 7_200, fs=48_000)
        self._state = np.zeros(len(self._fir) - 1, dtype=np.float64)
        self._phase = 0

    def process(self, pcm: np.ndarray) -> np.ndarray:
        """! @brief Convert one contiguous mono audio block.
        @param self Instance.
        @param pcm Input audio at 48 kHz.
        @return Normalized mono audio at 16 kHz.
        """
        if pcm.ndim != 1:
            raise ValueError("Expected mono PCM")
        if not len(pcm):
            return np.empty(0, dtype=np.float32)
        filtered, self._state = signal.lfilter(self._fir, [1.0], pcm, zi=self._state)
        result = filtered[self._phase :: 3].astype(np.float32)
        self._phase = (self._phase - len(filtered)) % 3
        result = np.nan_to_num(result, nan=0.0, posinf=1.0, neginf=-1.0)
        np.clip(result, -1.0, 1.0, out=result)
        return np.asarray(result, dtype=np.float32)


class AuxiliaryNoaaIqBridge:
    """!
    @brief Stream 2.4 MSPS U8 IQ into a lease-guarded NOAA PCM session.
    """

    def __init__(self, session: Any, *, demodulator: Any = None) -> None:
        """!
        @brief Provide   init   behavior.
        @param self The current instance.
        @param session The session value.
        @param demodulator The demodulator value.
        """
        self.session = session
        self.demodulator = demodulator or NbfmMonoDemodulator()
        self._resampler = NoaaPcmResampler()
        self.iq_blocks = 0
        self.pcm_samples = 0
        self.pcm_peak = 0.0
        self.pcm_sum_squares = 0.0
        self.pcm_clipped_samples = 0

    def process(self, iq_block: Any) -> int:
        """!
        @brief Demodulate one auxiliary IQ block and forward 16 kHz PCM.
        @param self The current instance.
        @param iq_block The iq block value.
        @return The operation result.
        """
        # Check ownership before doing expensive DSP or consuming any IQ.
        self.session.require_weather()
        pcm48 = self.demodulator.process(iq_block)
        if not len(pcm48):
            return 0
        pcm16 = self._resampler.process(pcm48)
        if len(pcm16):
            self.pcm_peak = max(self.pcm_peak, float(np.max(np.abs(pcm16))))
            self.pcm_sum_squares += float(np.sum(pcm16.astype(np.float64) ** 2))
            self.pcm_clipped_samples += int(np.count_nonzero(np.abs(pcm16) >= 1.0))
            self.session.feed(pcm16)
        self.iq_blocks += 1
        self.pcm_samples += len(pcm16)
        return len(pcm16)
