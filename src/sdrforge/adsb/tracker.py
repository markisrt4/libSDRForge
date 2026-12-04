"""!
@brief Aggregate ADS-B aircraft state and expire stale CPR position pairs.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite

from .cpr import decode_global, decode_surface_local
from .protocol import AdsbMessage


@dataclass(frozen=True)
class Aircraft:
    """!
    @brief Current decoded aircraft state and last observation time.
    """

    icao: str
    last_seen: float
    callsign: str | None = None
    altitude_ft: int | None = None
    speed_kt: float | None = None
    heading_deg: float | None = None
    vertical_rate_fpm: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    emitter_type_code: int | None = None
    emitter_category: int | None = None
    squawk: str | None = None
    emergency_state: int | None = None
    on_ground: bool | None = None
    airspeed_kt: float | None = None
    airspeed_is_true: bool | None = None
    magnetic_heading_deg: float | None = None
    vertical_rate_is_barometric: bool | None = None
    gnss_altitude_m: int | None = None
    selected_altitude_ft: int | None = None
    selected_altitude_is_fms: bool | None = None
    nac_p: int | None = None
    message_count: int = 0
    signal_dbfs: float | None = None
    selected_heading_deg: float | None = None


class AircraftTracker:
    """!
    @brief Merge validated aircraft messages using a monotonic clock.
    """

    def __init__(self, *, ttl_seconds: float = 120, cpr_pair_seconds: float = 10):
        """!
        @brief Initialize aircraft and CPR expiration windows.
        @param self The aircraft tracker.
        @param ttl_seconds Aircraft expiration age in seconds.
        @param cpr_pair_seconds Maximum age difference for CPR pairing.
        """
        if ttl_seconds <= 0 or cpr_pair_seconds <= 0:
            raise ValueError("timeouts must be positive")
        self.ttl_seconds = ttl_seconds
        self.cpr_pair_seconds = cpr_pair_seconds
        self._aircraft: dict[str, Aircraft] = {}
        self._cpr: dict[str, dict[bool, tuple[float, int, int]]] = {}
        self._last_now: float | None = None
        self._position_times: dict[str, float] = {}

    def update(
        self, message: AdsbMessage, now: float, *, signal_dbfs: float | None = None
    ) -> Aircraft:
        """!
        @brief Merge one decoded ADS-B message into an aircraft track.
        @param self The aircraft tracker.
        @param message Decoded ADS-B message.
        @param now Monotonic observation time.
        @param signal_dbfs Optional relative received pulse power.
        @return Updated aircraft state.
        """
        self._check_time(now)
        self.expire(now)
        current = self._aircraft.get(message.icao, Aircraft(message.icao, now))
        updated = replace(
            current,
            last_seen=now,
            message_count=current.message_count + 1,
            signal_dbfs=signal_dbfs
            if signal_dbfs is not None and isfinite(signal_dbfs)
            else current.signal_dbfs,
            selected_heading_deg=message.selected_heading_deg
            if message.selected_heading_deg is not None
            else current.selected_heading_deg,
            gnss_altitude_m=message.gnss_altitude_m
            if message.gnss_altitude_m is not None
            else current.gnss_altitude_m,
            selected_altitude_ft=message.selected_altitude_ft
            if message.selected_altitude_ft is not None
            else current.selected_altitude_ft,
            selected_altitude_is_fms=message.selected_altitude_is_fms
            if message.selected_altitude_is_fms is not None
            else current.selected_altitude_is_fms,
            nac_p=message.nac_p if message.nac_p is not None else current.nac_p,
            airspeed_kt=message.airspeed_kt
            if message.airspeed_kt is not None
            else current.airspeed_kt,
            airspeed_is_true=message.airspeed_is_true
            if message.airspeed_is_true is not None
            else current.airspeed_is_true,
            magnetic_heading_deg=message.magnetic_heading_deg
            if message.magnetic_heading_deg is not None
            else current.magnetic_heading_deg,
            vertical_rate_is_barometric=message.vertical_rate_is_barometric
            if message.vertical_rate_is_barometric is not None
            else current.vertical_rate_is_barometric,
            emitter_type_code=message.emitter_type_code
            if message.emitter_type_code is not None
            else current.emitter_type_code,
            emitter_category=message.emitter_category
            if message.emitter_category is not None
            else current.emitter_category,
            squawk=message.squawk if message.squawk is not None else current.squawk,
            emergency_state=message.emergency_state
            if message.emergency_state is not None
            else current.emergency_state,
            on_ground=message.on_ground if message.on_ground is not None else current.on_ground,
            callsign=message.callsign if message.callsign is not None else current.callsign,
            altitude_ft=message.altitude_ft
            if message.altitude_ft is not None
            else current.altitude_ft,
            speed_kt=message.speed_kt if message.speed_kt is not None else current.speed_kt,
            heading_deg=message.heading_deg
            if message.heading_deg is not None
            else current.heading_deg,
            vertical_rate_fpm=(
                message.vertical_rate_fpm
                if message.vertical_rate_fpm is not None
                else current.vertical_rate_fpm
            ),
        )
        if message.on_ground is not None and current.on_ground != message.on_ground:
            self._cpr.pop(message.icao, None)
            if message.on_ground:
                updated = replace(updated, latitude=None, longitude=None, altitude_ft=None)
        if (
            message.cpr_odd is not None
            and message.cpr_lat is not None
            and message.cpr_lon is not None
        ):
            pair = self._cpr.setdefault(message.icao, {})
            pair[message.cpr_odd] = (now, message.cpr_lat, message.cpr_lon)
            if message.on_ground:
                reference_time = self._position_times.get(message.icao)
                if (
                    reference_time is not None
                    and now - reference_time <= 30
                    and current.latitude is not None
                    and current.longitude is not None
                ):
                    position = decode_surface_local(
                        message.cpr_lat,
                        message.cpr_lon,
                        odd=message.cpr_odd,
                        reference=(current.latitude, current.longitude),
                    )
                    if position is not None:
                        updated = replace(updated, latitude=position[0], longitude=position[1])
                        self._position_times[message.icao] = now
            elif False in pair and True in pair:
                even, odd = pair[False], pair[True]
                if abs(even[0] - odd[0]) <= self.cpr_pair_seconds:
                    position = decode_global(
                        even[1],
                        even[2],
                        odd[1],
                        odd[2],
                        most_recent_odd=odd[0] > even[0],
                    )
                    if position is not None:
                        updated = replace(updated, latitude=position[0], longitude=position[1])
                        self._position_times[message.icao] = now
        self._aircraft[message.icao] = updated
        return updated

    def expire(self, now: float) -> None:
        """!
        @brief Remove stale aircraft and CPR observations.
        @param self The aircraft tracker.
        @param now Current monotonic time.
        """
        self._check_time(now)
        for icao, aircraft in list(self._aircraft.items()):
            if now - aircraft.last_seen > self.ttl_seconds:
                del self._aircraft[icao]
                self._position_times.pop(icao, None)
                self._cpr.pop(icao, None)
        for icao, pair in list(self._cpr.items()):
            for parity, (timestamp, _, _) in list(pair.items()):
                if now - timestamp > self.cpr_pair_seconds:
                    del pair[parity]
            if not pair:
                del self._cpr[icao]

    def snapshot(self, now: float) -> tuple[Aircraft, ...]:
        """!
        @brief Return sorted, non-expired aircraft states.
        @param self The aircraft tracker.
        @param now Current monotonic time.
        @return Snapshot of tracked aircraft.
        """
        self.expire(now)
        return tuple(sorted(self._aircraft.values(), key=lambda a: a.icao))

    def _check_time(self, now: float) -> None:
        if self._last_now is not None and now < self._last_now:
            raise ValueError("monotonic time cannot go backwards")
        self._last_now = now
