from __future__ import annotations

from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    TZ_LOCAL = ZoneInfo("America/Fortaleza")
except Exception:
    TZ_LOCAL = timezone(timedelta(hours=-3))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def current_year_local() -> int:
    return datetime.now(TZ_LOCAL).year


def format_dt_br(dt: datetime | None) -> str:
    """Converte datetime UTC/aware para fuso America/Fortaleza (UTC-3) no padrão dd/mm/aaaa HH:MM."""
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ_LOCAL).strftime("%d/%m/%Y %H:%M")
