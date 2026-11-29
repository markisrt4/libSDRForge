"""!
@brief Thread-safe handoff of immutable ADS-B telemetry.
"""

import json
from dataclasses import asdict
from threading import Lock

from sdrforge.adsb.snapshot import AdsbSnapshot


class AdsbSnapshotStore:
    """! @brief Retain the latest complete receiver publication."""

    def __init__(self) -> None:
        """!
        @brief Initialize an empty snapshot store.
        @param self Current instance.
        """
        self._lock = Lock()
        self._latest: AdsbSnapshot | None = None

    def publish(self, snapshot: AdsbSnapshot) -> None:
        """!
        @brief Replace the latest snapshot from the single acquisition owner.
        @param self Current instance.
        @param snapshot Immutable receiver publication.
        """
        with self._lock:
            previous = self._latest
            if (
                previous is not None
                and previous.publisher_id == snapshot.publisher_id
                and snapshot.sequence <= previous.sequence
            ):
                return
            self._latest = snapshot

    def latest(self) -> AdsbSnapshot | None:
        """!
        @brief Read the latest immutable publication.
        @param self Current instance.
        @return Latest snapshot, or None before publication.
        """
        with self._lock:
            return self._latest


def snapshot_payload(snapshot: AdsbSnapshot) -> dict[str, object]:
    """!
    @brief Convert a full snapshot to a transport payload.
    @param snapshot Immutable receiver publication.
    @return Transport payload with aircraft and acquisition metrics.
    """
    payload = asdict(snapshot)
    payload["schema_version"] = 1
    payload["metrics"] = dict(snapshot.metrics)
    return payload


def encode_snapshot(snapshot: AdsbSnapshot) -> str:
    """!
    @brief Encode a snapshot as JSON.
    @param snapshot Immutable receiver publication.
    @return JSON document.
    """
    return json.dumps(
        snapshot_payload(snapshot), allow_nan=False, separators=(",", ":")
    )
