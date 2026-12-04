"""Regression coverage for expanded ADS-B aircraft telemetry."""

from sdrforge.adsb.protocol import append_crc, decode_message
from sdrforge.adsb.tracker import AircraftTracker


def _frame(*fields: tuple[int, int, int]) -> bytes:
    value = (17 << 83) | (0xABCDEF << 56)
    for start, length, bits in fields:
        value |= bits << (88 - start - length + 1)
    return append_crc(value.to_bytes(11, "big"))


def test_emitter_category_and_count() -> None:
    message = decode_message(_frame((33, 5, 4), (38, 3, 3)))
    assert message is not None
    assert message.emitter_type_code == 4
    assert message.emitter_category == 3
    tracker = AircraftTracker()
    assert tracker.update(message, 1).message_count == 1
    assert tracker.update(message, 2).message_count == 2


def test_emergency_squawk() -> None:
    # Mode A identity bit order: C1 A1 C2 A2 C4 A4 X B1 D1 B2 D2 B4 D4.
    message = decode_message(_frame((33, 5, 28), (38, 3, 1), (41, 3, 1), (44, 13, 0x0AAA)))
    assert message is not None
    assert message.squawk == "7700"
    assert message.emergency_state == 1


def test_airspeed_is_distinct_from_ground_speed() -> None:
    message = decode_message(
        _frame(
            (33, 5, 19),
            (38, 3, 3),
            (46, 1, 1),
            (47, 10, 256),
            (57, 1, 1),
            (58, 10, 201),
            (68, 1, 1),
            (70, 9, 3),
        )
    )
    assert message is not None
    assert message.airspeed_kt == 200
    assert message.airspeed_is_true is True
    assert message.magnetic_heading_deg == 90
    assert message.speed_kt is None
    assert message.heading_deg is None
    assert message.vertical_rate_fpm == 128
    assert message.vertical_rate_is_barometric is True
    aircraft = AircraftTracker().update(message, 1)
    assert aircraft.airspeed_kt == 200
    assert aircraft.speed_kt is None


def test_surface_status() -> None:
    message = decode_message(_frame((33, 5, 5)))
    assert message is not None
    assert message.on_ground is True
    assert message.cpr_lat == 0
    assert AircraftTracker().update(message, 1).latitude is None


def test_target_altitude_and_accuracy() -> None:
    message = decode_message(
        _frame((33, 5, 29), (38, 2, 1), (40, 1, 1), (41, 11, 1001), (71, 4, 8))
    )
    assert message is not None
    assert message.selected_altitude_ft == 32000
    assert message.selected_altitude_is_fms is True
    assert message.nac_p == 8
    assert message.altitude_ft is None


def test_geometric_altitude_is_separate() -> None:
    message = decode_message(_frame((33, 5, 20), (41, 12, 1200)))
    assert message is not None
    assert message.gnss_altitude_m == 1200
    assert message.altitude_ft is None


def test_missing_fields_are_not_invented() -> None:
    message = decode_message(_frame((33, 5, 4)))
    assert message is not None
    assert message.selected_altitude_ft is None
    assert message.gnss_altitude_m is None
    assert message.nac_p is None


def test_selected_heading() -> None:
    message = decode_message(_frame((33, 5, 29), (38, 2, 1), (62, 1, 1), (63, 9, 128)))
    assert message is not None
    assert message.selected_heading_deg == 90
    assert message.heading_deg is None


def test_signal_measurement_retained_only_for_valid_frame() -> None:
    from sdrforge.adsb.receiver_session import AdsbReceiverSession

    session = AdsbReceiverSession()
    raw = _frame((33, 5, 4))
    aircraft = session.accept(raw, 1, signal_dbfs=-12.0)
    assert aircraft is not None
    assert aircraft.signal_dbfs == -12.0
    assert session.accept(raw[:-1], 2, signal_dbfs=-3.0) is None
    assert session.tracker.snapshot(2)[0].signal_dbfs == -12.0


def test_surface_local_reference() -> None:
    from sdrforge.adsb.cpr import decode_surface_local

    position = decode_surface_local(0, 0, odd=False, reference=(0.01, -0.01))
    assert position == (0.0, 0.0)


def test_snapshot_preserves_original_and_expanded_fields() -> None:
    from sdrforge.adsb.acquisition import AdsbIqAcquisition
    from sdrforge.adsb.snapshot import AdsbSnapshotPublisher
    from sdrforge.adsb.snapshot_store import snapshot_payload

    acquisition = AdsbIqAcquisition()
    acquisition.session.accept(_frame((33, 5, 4), (38, 3, 3)), 1, signal_dbfs=-12.0)
    snapshot = AdsbSnapshotPublisher("test").capture(acquisition, now=1, running=True)
    payload = snapshot_payload(snapshot)
    assert payload["schema_version"] == 1
    aircraft = payload["aircraft"][0]
    assert aircraft["icao"] == "ABCDEF"
    assert aircraft["last_seen"] == 1
    assert aircraft["altitude_ft"] is None
    assert aircraft["emitter_category"] == 3
    assert aircraft["signal_dbfs"] == -12.0
    assert aircraft["message_count"] == 1
