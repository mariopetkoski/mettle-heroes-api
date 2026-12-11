import sqlite3
from datetime import datetime, time, timedelta

from heroes_api.bookings import busy_hero_ids
from heroes_api.db import SHIFTS


def within_shift(start: datetime, end: datetime, shift: tuple[str, str]) -> bool:
    """True when [start, end) fits inside a single occurrence of the shift."""
    shift_start, shift_end = (time.fromisoformat(value) for value in shift)
    if shift_start < shift_end:
        if not shift_start <= start.time() < shift_end:
            return False
        shift_ends_at = datetime.combine(start.date(), shift_end)
    elif start.time() >= shift_start:
        shift_ends_at = datetime.combine(start.date() + timedelta(days=1), shift_end)
    elif start.time() < shift_end:
        shift_ends_at = datetime.combine(start.date(), shift_end)
    else:
        return False
    return end <= shift_ends_at


def available_heroes(conn: sqlite3.Connection, start: datetime, end: datetime) -> list[dict]:
    busy = busy_hero_ids(conn, start, end)
    heroes = conn.execute("SELECT id, name, power FROM heroes ORDER BY id").fetchall()
    return [
        {"name": hero["name"], "power": hero["power"]}
        for hero in heroes
        if hero["id"] not in busy
        and (hero["name"] not in SHIFTS or within_shift(start, end, SHIFTS[hero["name"]]))
    ]
