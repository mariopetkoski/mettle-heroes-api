from datetime import datetime

import pytest

from heroes_api import bookings, db
from heroes_api.models import BookingIn


def book(client, client_id, hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00"):
    return client.post(
        "/bookings",
        json={"client_id": client_id, "hero": hero, "start": start, "end": end, "mission": "Market patrol"},
    )


def test_list_heroes_returns_the_signed_roster(client):
    response = client.get("/heroes")

    assert response.status_code == 200
    names = [h["name"] for h in response.json()]
    assert len(names) == 15
    assert "Findwell" in names
    assert "Lady Lanyard" in names


def test_book_hero_for_a_mission(client, harbour_council):
    response = book(client, harbour_council["id"])

    assert response.status_code == 201
    body = response.json()
    assert body["hero"] == "Brisk"
    assert body["hours"] == 3


def test_booking_an_unknown_hero_returns_404(client, harbour_council):
    response = book(client, harbour_council["id"], hero="Nobody In Particular")

    assert response.status_code == 404


def test_booking_for_an_unknown_client_returns_404(client):
    response = book(client, 999)

    assert response.status_code == 404


def test_booking_must_end_after_it_starts(client, harbour_council):
    response = book(client, harbour_council["id"], start="2026-09-14T12:00", end="2026-09-14T09:00")

    assert response.status_code == 422


def test_booking_with_a_timezone_offset_returns_422(client, harbour_council):
    response = book(client, harbour_council["id"], start="2026-09-14T07:00+05:00", end="2026-09-14T09:00+05:00")

    assert response.status_code == 422


def test_booking_with_an_offset_on_one_end_returns_422(client, harbour_council):
    response = book(client, harbour_council["id"], start="2026-09-14T07:00", end="2026-09-14T09:00Z")

    assert response.status_code == 422


def test_list_bookings_for_a_client(client, harbour_council):
    book(client, harbour_council["id"], hero="Quorum")
    book(client, harbour_council["id"], hero="Pivot")

    response = client.get(f"/clients/{harbour_council['id']}/bookings")

    assert response.status_code == 200
    assert [b["hero"] for b in response.json()] == ["Quorum", "Pivot"]


# HB-108: which heroes are free in a time window


def available(client, start, end):
    return client.get("/heroes/available", params={"start": start, "end": end})


def available_names(client, start, end):
    response = available(client, start, end)
    assert response.status_code == 200
    return [h["name"] for h in response.json()]


def test_available_heroes_match_the_roster_shape_and_order(client):
    response = available(client, "2026-09-14T09:00", "2026-09-14T12:00")

    assert response.status_code == 200
    assert response.json() == client.get("/heroes").json()


def test_all_fifteen_heroes_are_free_with_no_bookings(client):
    names = available_names(client, "2026-09-14T09:00", "2026-09-14T12:00")

    assert len(names) == 15


def test_hero_with_an_overlapping_booking_is_not_available(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available_names(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert "Brisk" not in names
    assert len(names) == 14


def test_hero_with_a_partial_overlap_is_not_available(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available_names(client, "2026-09-14T11:00", "2026-09-14T13:00")

    assert "Brisk" not in names


def test_a_booking_by_another_client_still_makes_the_hero_busy(client, harbour_council):
    other = client.post("/clients", json={"name": "Wrenfield Town Council", "plan": "Pro", "seats": 2}).json()
    book(client, other["id"], start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available_names(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert "Brisk" not in names


def test_hero_whose_booking_ends_when_the_window_starts_is_available(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available_names(client, "2026-09-14T12:00", "2026-09-14T14:00")

    assert "Brisk" in names


def test_hero_whose_booking_starts_when_the_window_ends_is_available(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available_names(client, "2026-09-14T07:00", "2026-09-14T09:00")

    assert "Brisk" in names


def test_booking_that_contains_the_window_makes_the_hero_busy(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T08:00", end="2026-09-14T18:00")

    names = available_names(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert "Brisk" not in names


def test_booking_inside_the_window_makes_the_hero_busy(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T10:00", end="2026-09-14T11:00")

    names = available_names(client, "2026-09-14T08:00", "2026-09-14T18:00")

    assert "Brisk" not in names


def test_a_booking_for_one_hero_leaves_the_others_available(client, harbour_council):
    book(client, harbour_council["id"], start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available_names(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert len(names) == 14
    assert "Findwell" in names


def test_available_without_start_or_end_returns_422(client):
    assert client.get("/heroes/available", params={"end": "2026-09-14T12:00"}).status_code == 422
    assert client.get("/heroes/available", params={"start": "2026-09-14T09:00"}).status_code == 422


def test_available_with_an_invalid_time_returns_422(client):
    response = available(client, "tomorrow", "2026-09-14T12:00")

    assert response.status_code == 422


def test_available_with_end_not_after_start_returns_422(client):
    assert available(client, "2026-09-14T12:00", "2026-09-14T09:00").status_code == 422
    assert available(client, "2026-09-14T09:00", "2026-09-14T09:00").status_code == 422


def test_available_with_a_timezone_offset_returns_422(client):
    response = available(client, "2026-09-14T09:00+01:00", "2026-09-14T12:00+01:00")

    assert response.status_code == 422


# The shared overlap check, called directly (HB-101 reuses it)


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(str(tmp_path / "clashes.db"))
    db.init_db(connection)
    connection.execute(
        "INSERT INTO clients (name, plan, seats) VALUES (?, ?, ?)",
        ("Brindlemouth Harbour Council", "Max", 10),
    )
    connection.commit()
    yield connection
    connection.close()


def add_booking(conn, hero, start, end, mission="Market patrol"):
    return bookings.create_booking(
        conn,
        BookingIn(
            client_id=1,
            hero=hero,
            mission=mission,
            start=datetime.fromisoformat(start),
            end=datetime.fromisoformat(end),
        ),
    )


def hero_id(conn, name):
    return conn.execute("SELECT id FROM heroes WHERE name = ?", (name,)).fetchone()["id"]


def at(text):
    return datetime.fromisoformat(text)


def test_find_clashes_returns_the_overlapping_booking(conn):
    add_booking(conn, "Merge Lane", "2026-07-28T09:00", "2026-07-28T12:00", mission="Eastgate bridge reopening")

    clashes = bookings.find_clashes(conn, at("2026-07-28T10:00"), at("2026-07-28T11:00"))

    assert len(clashes) == 1
    assert clashes[0]["hero"] == "Merge Lane"
    assert clashes[0]["mission"] == "Eastgate bridge reopening"


def test_find_clashes_ignores_back_to_back_bookings(conn):
    add_booking(conn, "Brisk", "2026-09-14T07:00", "2026-09-14T09:00")
    add_booking(conn, "Brisk", "2026-09-14T12:00", "2026-09-14T14:00")

    clashes = bookings.find_clashes(conn, at("2026-09-14T09:00"), at("2026-09-14T12:00"))

    assert clashes == []


def test_find_clashes_filters_by_hero(conn):
    add_booking(conn, "Brisk", "2026-09-14T09:00", "2026-09-14T12:00")
    add_booking(conn, "Pivot", "2026-09-14T09:00", "2026-09-14T12:00")

    clashes = bookings.find_clashes(
        conn, at("2026-09-14T10:00"), at("2026-09-14T11:00"), hero_id=hero_id(conn, "Brisk")
    )

    assert [c["hero"] for c in clashes] == ["Brisk"]


def test_find_clashes_without_hero_returns_clashes_for_all_heroes(conn):
    add_booking(conn, "Brisk", "2026-09-14T09:00", "2026-09-14T12:00")
    add_booking(conn, "Pivot", "2026-09-14T09:00", "2026-09-14T12:00")

    clashes = bookings.find_clashes(conn, at("2026-09-14T10:00"), at("2026-09-14T11:00"))

    assert sorted(c["hero"] for c in clashes) == ["Brisk", "Pivot"]
