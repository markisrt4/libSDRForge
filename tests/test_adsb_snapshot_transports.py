"""Hardware-free ADS-B snapshot transport tests."""

import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
from unittest.mock import Mock

import pytest

from sdrforge.adsb.acquisition import AdsbIqAcquisition
from sdrforge.adsb.snapshot import AdsbSnapshotPublisher
from sdrforge.adsb.snapshot_store import AdsbSnapshotStore, snapshot_payload
from sdrforge.interfaces.receiver_control_if import ReceiverControlIf
from sdrforge.protocols.rest.server import RestControlServer
from sdrforge.telemetry.stream import TelemetryStream


def test_aircraft_expiration() -> None:
    acquisition = AdsbIqAcquisition()
    acquisition.session.accept(bytes.fromhex("8D40621D58C382D690C8AC2863A7"), 1.0)
    publisher = AdsbSnapshotPublisher("test")
    first = publisher.capture(acquisition, now=1.0, running=True)
    assert len(first.aircraft) == 1
    expired = publisher.capture(acquisition, now=122.0, running=True)
    assert expired.aircraft == ()
    assert expired.sequence == first.sequence + 1
    assert len(first.aircraft) == 1


@pytest.mark.parametrize("enabled", [True, False])
def test_rest_aircraft_snapshot(enabled: bool) -> None:
    store = AdsbSnapshotStore()
    server = RestControlServer(
        Mock(spec=ReceiverControlIf),
        port=0,
        adsb_snapshots=store if enabled else None,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}/v1/adsb"

    def get(path: str) -> dict:
        with urlopen(base + path, timeout=2) as response:
            return json.load(response)

    try:
        if not enabled:
            with pytest.raises(HTTPError) as error:
                get("/aircraft")
            assert error.value.code == 404
            return
        assert get("/aircraft") == {"schema_version": 1, "payload": None}
        acquisition = AdsbIqAcquisition()
        publisher = AdsbSnapshotPublisher("test")
        snapshot = publisher.capture(acquisition, now=1.0, running=True)
        store.publish(snapshot)
        payload = get("/aircraft")
        assert payload["aircraft"] == []
        assert payload["publisher_id"] == "test"
        assert payload["sequence"] == 1
        assert "aircraft" not in get("/status")
        store.publish(publisher.capture(acquisition, now=2.0, running=False))
        assert get("/aircraft")["running"] is False
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_zmq_snapshot_delivery() -> None:
    publisher = Mock()
    publisher.publish.return_value = True
    stream = TelemetryStream(publisher_factory=lambda: publisher)
    snapshot = AdsbSnapshotPublisher("test").capture(
        AdsbIqAcquisition(), now=1.0, running=True
    )
    stream.start()
    try:
        assert stream.submit_adsb(snapshot)
    finally:
        stream.stop()
    publisher.publish.assert_called_once_with(
        "adsb.snapshot", snapshot_payload(snapshot)
    )
    publisher.close.assert_called_once()
