"""!
@brief Transport-independent ADS-B receiver snapshots.
"""

from dataclasses import dataclass

from sdrforge.adsb.acquisition import AdsbIqAcquisition
from sdrforge.adsb.receiver_session import ReceiverStatistics
from sdrforge.adsb.tracker import Aircraft


@dataclass(frozen=True)
class AdsbSnapshot:
    """! @brief Complete aircraft state for one receiver publication."""

    publisher_id: str
    sequence: int
    received_at: float
    running: bool
    aircraft: tuple[Aircraft, ...]
    statistics: ReceiverStatistics
    metrics: tuple[tuple[str, int | float], ...]


class AdsbSnapshotPublisher:
    """! @brief Build ordered snapshots on the acquisition owner thread."""

    def __init__(self, publisher_id: str) -> None:
        """!
        @brief Initialize a publication session.
        @param self Current instance.
        @param publisher_id Unique identifier for this receiver session.
        """
        if not publisher_id:
            raise ValueError("publisher_id must not be empty")
        self._publisher_id = publisher_id
        self._sequence = 0

    def capture(
        self,
        acquisition: AdsbIqAcquisition,
        *,
        now: float,
        running: bool,
    ) -> AdsbSnapshot:
        """!
        @brief Capture complete state, expiring stale tracks.
        @param self Current instance.
        @param acquisition Acquisition owned by the calling thread.
        @param now Monotonic observation time.
        @param running Whether the receiver is active.
        @return Immutable full snapshot.
        """
        stats = acquisition.session.statistics(now)
        aircraft = acquisition.session.tracker.snapshot(now) if running else ()
        self._sequence += 1
        return AdsbSnapshot(
            publisher_id=self._publisher_id,
            sequence=self._sequence,
            received_at=now,
            running=running,
            aircraft=aircraft,
            statistics=stats,
            metrics=tuple(sorted(acquisition.metrics().items())),
        )
