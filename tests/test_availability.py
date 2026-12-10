from datetime import datetime

import pytest

from heroes_api import bookings, db


def book(client, client_id, hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00", mission="Market patrol"):
    return client.post(
        "/bookings",
        json={"client_id": client_id, "hero": hero, "start": start, "end": end, "mission": mission},
    )


def available(client, start, end):
    return client.get("/heroes/available", params={"start": start, "end": end})


def names(response):
    return [h["name"] for h in response.json()]


def test_all_heroes_are_free_when_nothing_is_booked(client):
    response = available(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert response.status_code == 200
    assert response.json() == client.get("/heroes").json()
    assert len(response.json()) == 15


def test_a_hero_on_a_mission_is_not_free(client, harbour_council):
    book(client, harbour_council["id"], hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00")

    response = available(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert response.status_code == 200
    assert "Brisk" not in names(response)
    assert len(names(response)) == 14


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-09-14T08:00", "2026-09-14T13:00"),  # window covers the booking
        ("2026-09-14T10:00", "2026-09-14T11:00"),  # window inside the booking
        ("2026-09-14T08:00", "2026-09-14T10:00"),  # window overlaps the booking's start
        ("2026-09-14T11:00", "2026-09-14T13:00"),  # window overlaps the booking's end
    ],
)
def test_any_overlap_makes_the_hero_busy(client, harbour_council, start, end):
    book(client, harbour_council["id"], hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00")

    assert "Brisk" not in names(available(client, start, end))


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-09-14T12:00", "2026-09-14T14:00"),  # booking ends when the window starts
        ("2026-09-14T07:00", "2026-09-14T09:00"),  # booking starts when the window ends
    ],
)
def test_a_booking_that_only_touches_the_window_leaves_the_hero_free(client, harbour_council, start, end):
    book(client, harbour_council["id"], hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00")

    assert "Brisk" in names(available(client, start, end))


def test_a_booking_by_another_client_makes_the_hero_busy(client, harbour_council):
    other = client.post("/clients", json={"name": "Eastgate Traders", "plan": "Pro", "seats": 2}).json()
    book(client, other["id"], hero="Merge Lane")

    assert "Merge Lane" not in names(available(client, "2026-09-14T10:00", "2026-09-14T11:00"))


def test_only_the_booked_hero_is_excluded(client, harbour_council):
    book(client, harbour_council["id"], hero="Quorum")

    result = names(available(client, "2026-09-14T10:00", "2026-09-14T11:00"))

    assert "Quorum" not in result
    assert "Brisk" in result


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-09-14T12:00", "end": "2026-09-14T09:00"},  # end before start
        {"start": "2026-09-14T09:00", "end": "2026-09-14T09:00"},  # empty window
        {"start": "2026-09-14T09:00"},  # end missing
    ],
)
def test_a_bad_window_returns_422(client, params):
    response = client.get("/heroes/available", params=params)

    assert response.status_code == 422


def test_overlapping_bookings_names_the_clashing_mission(tmp_path):
    conn = db.connect(str(tmp_path / "unit.db"))
    db.init_db(conn)
    conn.execute("INSERT INTO clients (name, plan, seats) VALUES ('Harbour', 'Max', 1)")
    hero_id = conn.execute("SELECT id FROM heroes WHERE name = 'Merge Lane'").fetchone()["id"]
    conn.executemany(
        "INSERT INTO bookings (client_id, hero_id, mission, start, end) VALUES (1, ?, ?, ?, ?)",
        [
            (hero_id, "Eastgate bridge reopening", "2026-07-28T09:00", "2026-07-28T12:00"),
            (hero_id, "Supermarket car park", "2026-07-28T12:00", "2026-07-28T14:00"),
        ],
    )

    clashes = bookings.overlapping_bookings(conn, datetime(2026, 7, 28, 10), datetime(2026, 7, 28, 12))

    assert [(b["hero"], b["mission"]) for b in clashes] == [("Merge Lane", "Eastgate bridge reopening")]
