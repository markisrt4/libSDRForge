"""Managed fixed-frequency ADS-B receiver backend."""

from threading import Event, Thread

from sdrforge.adsb.live_receiver import LiveAdsbReceiver


class ManagedAdsbReceiver:
    """! @brief Adapt an exclusively leased ADS-B receiver to ReceiverManager."""

    def __init__(self, receiver: LiveAdsbReceiver) -> None:
        self.receiver = receiver
        self._stop = Event()
        self._thread: Thread | None = None
        self.worker_error: str | None = None

    @property
    def worker_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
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
        self._stop.set()
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(timeout=5.0)
            if self._thread.is_alive():
                raise RuntimeError("ADS-B worker did not stop")
        if not self.receiver.hardware_released:
            raise RuntimeError("ADS-B hardware release is unconfirmed")
        self._thread = None

    def get_release_status(self) -> dict[str, object]:
        return {
            "hardware_released": not self.worker_alive
            and self.receiver.hardware_released,
            "release_error": self.worker_error,
        }

    def set_frequency(self, hz: int) -> None:
        if hz != self.get_frequency():
            raise ValueError("ADS-B requires 1090 MHz")

    def get_frequency(self) -> int:
        return 1_090_000_000

    def set_mode(self, mode: str, bandwidth: int) -> None:
        if mode.upper() != "ADSB" or bandwidth not in (0, 2_000_000):
            raise ValueError("ADS-B requires ADSB mode")

    def get_mode(self) -> tuple[str, int]:
        return "ADSB", 2_000_000

    def get_signal_strength(self) -> float | None:
        return None

    def get_snr(self) -> float | None:
        return None

    def get_rds(self) -> str | None:
        return None

    def get_rf_configuration(self) -> dict[str, object]:
        return {"frequency_hz": self.get_frequency(), "mode": "ADSB"}

    def set_rf_configuration(self, changes: dict[str, object]) -> None:
        if changes:
            raise ValueError("ADS-B RF configuration is fixed at construction")

    def set_muted(self, muted: bool) -> None:
        if not muted:
            raise ValueError("ADS-B does not produce audio")

    def get_muted(self) -> bool:
        return True
