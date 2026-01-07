import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict
from urllib import request, error
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class TimeInfo:
    timezone: str
    datetime_iso: str
    hhmm: str


class TimeService:
    def __init__(self):
        self.timeout_sec = float(os.getenv("TIME_API_TIMEOUT_SEC", "8"))
        self.retries = int(os.getenv("TIME_API_RETRIES", "2"))
        self.backoff_sec = float(os.getenv("TIME_API_BACKOFF_SEC", "0.6"))

        self.worldtime_base = "https://worldtimeapi.org/api"
        self.timeapi_base = "https://timeapi.io/api/Time/current/zone"
        self.timezonedb_key = os.getenv("TIMEZONEDB_API_KEY")

    # -------------------------
    # Public
    # -------------------------
    def get_time(self, timezone: str) -> TimeInfo:
        errors: list[str] = []

        # WorldTimeAPI
        try:
            return self._from_worldtimeapi(timezone)
        except Exception as e:
            errors.append(f"WorldTimeAPI: {e}")

        #TimeAPI.io
        try:
            return self._from_timeapi_io(timezone)
        except Exception as e:
            errors.append(f"TimeAPI.io: {e}")

        # TimeZoneDB (optional)
        if self.timezonedb_key:
            try:
                return self._from_timezonedb(timezone)
            except Exception as e:
                errors.append(f"TimeZoneDB: {e}")

        # Fallback
        return self._fallback_time(timezone)

    # -------------------------
    # API implementations
    # -------------------------
    def _from_worldtimeapi(self, timezone: str) -> TimeInfo:
        url = f"{self.worldtime_base}/timezone/{timezone}"
        return self._fetch_with_retry(
            url,
            parse_fn=lambda d: d.get("datetime") or d.get("utc_datetime"),
            timezone=timezone,
        )

    def _from_timeapi_io(self, timezone: str) -> TimeInfo:
        url = f"{self.timeapi_base}?timeZone={timezone}"
        return self._fetch_with_retry(
            url,
            parse_fn=lambda d: d.get("dateTime"),
            timezone=timezone,
        )

    def _from_timezonedb(self, timezone: str) -> TimeInfo:
        url = (
            "https://api.timezonedb.com/v2.1/get-time-zone"
            f"?key={self.timezonedb_key}&format=json&by=zone&zone={timezone}"
        )
        return self._fetch_with_retry(
            url,
            parse_fn=lambda d: d.get("formatted"),
            timezone=timezone,
        )

    # -------------------------
    # Core fetch logic
    # -------------------------
    def _fetch_with_retry(self, url: str, parse_fn, timezone: str) -> TimeInfo:
        last_err: Exception | None = None

        for i in range(self.retries + 1):
            try:
                req = request.Request(
                    url,
                    headers={
                        "Accept": "application/json",
                        "User-Agent": "gangwon-agent/1.0",
                        "Connection": "close",
                    },
                )
                with request.urlopen(req, timeout=self.timeout_sec) as resp:
                    payload = resp.read().decode("utf-8", errors="replace")

                data: Dict[str, Any] = json.loads(payload)
                dt_str = parse_fn(data)
                if not dt_str:
                    raise RuntimeError("datetime field missing")

                dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                return TimeInfo(
                    timezone=timezone,
                    datetime_iso=dt.isoformat(),
                    hhmm=dt.strftime("%H:%M"),
                )

            except Exception as e:
                last_err = e
                if i < self.retries:
                    time.sleep(self.backoff_sec * (i + 1))

        raise RuntimeError(f"API failed after retries: {last_err}")

    # -------------------------
    # Fallback
    # -------------------------
    def _fallback_time(self, timezone: str) -> TimeInfo:
        now = datetime.now(ZoneInfo(timezone))
        return TimeInfo(
            timezone=timezone,
            datetime_iso=now.isoformat(),
            hhmm=now.strftime("%H:%M"),
        )
