# SPDX-License-Identifier: MIT
"""!
@brief Managed fixed-frequency ADS-B receiver backend.
"""

from threading import Event, Thread

from sdrforge.adsb.live_receiver import LiveAdsbReceiver


class ManagedAdsbReceiver:
    """! @brief Adapt an exclusively leased ADS-B receiver to ReceiverManager."""

    def __init__(self, receiver: LiveAdsbReceiver) -> None:
        """!
        @brief Initialize the managed receiver.
        @param self Current instance.
        @param receiver Exclusively leased receiver.
        """
        self.receiver = receiver
        self._stop = Event()
        self._thread: Thread | None = None
        self.worker_error: str | None = None

    @property
    def worker_alive(self) -> bool:
        """!
        @brief Report whether the acquisition worker is active.
        @param self Current instance.
        @return True while the worker is alive.
        """
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """!
        @brief Start exclusive acquisition and the worker.
        @param self Current instance.
        """
        if self.worker_alive:
            raise RuntimeError("ADS-B worker already active")
        if not self.receiver.hardware_released:
            raise RuntimeError("Previous hardware release is unconfirmed")
        self.worker_error = None
        self._stop.clear()
        self.receiver.start()
        self._thread = Thread(target=self._run, name="sdrforge-adsb", daemon=True)
        try:
            self._thread.start()
        except RuntimeError:
            self.receiver.close()
            raise

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                self.receiver.read_once()
        except Exception as exc:  # noqa: BLE001 - isolate acquisition worker failures
            self.worker_error = str(exc)
        finally:
            try:
                self.receiver.close()
            except Exception as exc:  # noqa: BLE001 - report cleanup failures
                self.worker_error = str(exc)

    def stop(self) -> None:
        """!
        @brief Stop acquisition and verify hardware release.
        @param self Current instance.
        """
        self._stop.set()
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(timeout=5.0)
            if self._thread.is_alive():
                raise RuntimeError("ADS-B worker did not stop")
        if not self.receiver.hardware_released:
            raise RuntimeError("ADS-B hardware release is unconfirmed")
        self._thread = None

    def get_release_status(self) -> dict[str, object]:
        """!
        @brief Report hardware release confirmation.
        @param self Current instance.
        @return Release status and error.
        """
        return {
            "hardware_released": not self.worker_alive
            and self.receiver.hardware_released,
            "release_error": self.worker_error,
        }

    def set_frequency(self, hz: int) -> None:
        """!
        @brief Validate fixed ADS-B frequency.
        @param self Current instance.
        @param hz Requested frequency in hertz.
        """
        if hz != self.get_frequency():
            raise ValueError("ADS-B requires 1090 MHz")

    def get_frequency(self) -> int:
        """!
        @brief Return the fixed ADS-B frequency.
        @param self Current instance.
        @return Frequency in hertz.
        """
        return 1_090_000_000

    def set_mode(self, mode: str, bandwidth: int) -> None:
        """!
        @brief Validate ADS-B demodulation configuration.
        @param self Current instance.
        @param mode Requested mode.
        @param bandwidth Requested bandwidth in hertz.
        """
        if mode.upper() != "ADSB" or bandwidth not in (0, 2_000_000):
            raise ValueError("ADS-B requires ADSB mode")

    def get_mode(self) -> tuple[str, int]:
        """!
        @brief Return ADS-B mode and bandwidth.
        @param self Current instance.
        @return Mode and bandwidth.
        """
        return "ADSB", 2_000_000

    def get_signal_strength(self) -> float | None:
        """!
        @brief Report unavailable signal strength.
        @param self Current instance.
        @return None.
        """
        return None

    def get_snr(self) -> float | None:
        """!
        @brief Report unavailable SNR.
        @param self Current instance.
        @return None.
        """
        return None

    def get_rds(self) -> str | None:
        """!
        @brief Report unavailable RDS.
        @param self Current instance.
        @return None.
        """
        return None

    def get_rf_configuration(self) -> dict[str, object]:
        """!
        @brief Return fixed RF configuration.
        @param self Current instance.
        @return RF configuration.
        """
        return {"frequency_hz": self.get_frequency(), "mode": "ADSB"}

    def set_rf_configuration(self, changes: dict[str, object]) -> None:
        """!
        @brief Reject unsupported RF configuration changes.
        @param self Current instance.
        @param changes Requested changes.
        """
        if changes:
            raise ValueError("ADS-B RF configuration is fixed at construction")

    def set_muted(self, muted: bool) -> None:
        """!
        @brief Validate audio mute state.
        @param self Current instance.
        @param muted Requested mute state.
        """
        if not muted:
            raise ValueError("ADS-B does not produce audio")

    def get_muted(self) -> bool:
        """!
        @brief Report the absence of audio.
        @param self Current instance.
        @return True.
        """
        return True
