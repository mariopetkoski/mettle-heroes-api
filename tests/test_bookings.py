import pytest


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


def test_list_bookings_for_a_client(client, harbour_council):
    book(client, harbour_council["id"], hero="Quorum")
    book(client, harbour_council["id"], hero="Pivot")

    response = client.get(f"/clients/{harbour_council['id']}/bookings")

    assert response.status_code == 200
    assert [b["hero"] for b in response.json()] == ["Quorum", "Pivot"]


# HB-108: heroes free in a time window. Brisk is booked 09:00-12:00 by the book() helper.

def available(client, start, end):
    return client.get(
        "/heroes/available",
        params={"start": f"2026-09-14T{start}", "end": f"2026-09-14T{end}"},
    )


def available_names(client, start, end):
    response = available(client, start, end)
    assert response.status_code == 200
    return [h["name"] for h in response.json()]


def test_available_lists_every_hero_when_nothing_is_booked(client):
    response = available(client, "09:00", "12:00")

    assert response.status_code == 200
    assert response.json() == client.get("/heroes").json()
    assert len(response.json()) == 15


@pytest.mark.parametrize(
    "start, end",
    [
        ("08:00", "10:00"),  # booking starts inside the window
        ("11:00", "13:00"),  # booking ends inside the window
        ("10:00", "11:00"),  # booking covers the whole window
        ("08:00", "13:00"),  # booking sits inside the window
    ],
    ids=["starts-inside", "ends-inside", "covers-window", "inside-window"],
)
def test_hero_with_an_overlapping_booking_is_not_available(client, harbour_council, start, end):
    book(client, harbour_council["id"])

    assert "Brisk" not in available_names(client, start, end)


def test_hero_whose_booking_ends_at_window_start_is_available(client, harbour_council):
    book(client, harbour_council["id"])

    assert "Brisk" in available_names(client, "12:00", "14:00")


def test_hero_whose_booking_starts_at_window_end_is_available(client, harbour_council):
    book(client, harbour_council["id"])

    assert "Brisk" in available_names(client, "07:00", "09:00")


def test_booking_one_hero_leaves_the_others_available(client, harbour_council):
    book(client, harbour_council["id"])

    names = available_names(client, "09:00", "12:00")

    roster = [h["name"] for h in client.get("/heroes").json()]
    assert names == [name for name in roster if name != "Brisk"]


def test_available_is_empty_when_every_hero_is_booked(client, harbour_council):
    for hero in client.get("/heroes").json():
        book(client, harbour_council["id"], hero=hero["name"])

    response = available(client, "09:00", "12:00")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("missing", ["start", "end"])
def test_available_without_start_or_end_returns_422(client, missing):
    params = {"start": "2026-09-14T09:00", "end": "2026-09-14T12:00"}
    del params[missing]

    response = client.get("/heroes/available", params=params)

    assert response.status_code == 422


def test_available_with_a_bad_time_returns_422(client):
    response = client.get("/heroes/available", params={"start": "tomorrow", "end": "2026-09-14T12:00"})

    assert response.status_code == 422


@pytest.mark.parametrize("end", ["08:00", "09:00"], ids=["before-start", "equal-to-start"])
def test_available_window_must_end_after_it_starts(client, end):
    response = available(client, "09:00", end)

    assert response.status_code == 422


@pytest.mark.parametrize("offset", ["Z", "+01:00"])
def test_available_rejects_times_with_an_offset(client, offset):
    response = client.get(
        "/heroes/available",
        params={"start": f"2026-09-14T09:00{offset}", "end": f"2026-09-14T12:00{offset}"},
    )

    assert response.status_code == 422


@pytest.fixture
def conn_with_brisk_booked(tmp_path):
    from heroes_api import db
    from heroes_api.bookings import create_booking
    from heroes_api.models import BookingIn

    conn = db.connect(str(tmp_path / "unit.db"))
    db.init_db(conn)
    conn.execute("INSERT INTO clients (name, plan, seats) VALUES ('Harbour Council', 'Max', 10)")
    conn.commit()
    create_booking(
        conn,
        BookingIn(client_id=1, hero="Brisk", mission="Market patrol", start="2026-09-14T09:00", end="2026-09-14T12:00"),
    )
    return conn


def hero_id(conn, name):
    return conn.execute("SELECT id FROM heroes WHERE name = ?", (name,)).fetchone()["id"]


def test_overlapping_bookings_for_one_hero_returns_its_clash(conn_with_brisk_booked):
    from datetime import datetime

    from heroes_api.bookings import overlapping_bookings

    conn = conn_with_brisk_booked
    start, end = datetime(2026, 9, 14, 10), datetime(2026, 9, 14, 11)

    clashes = overlapping_bookings(conn, start, end, hero_id=hero_id(conn, "Brisk"))

    assert [(b["hero"], b["mission"]) for b in clashes] == [("Brisk", "Market patrol")]
    assert overlapping_bookings(conn, start, end, hero_id=hero_id(conn, "Pivot")) == []


def test_overlapping_bookings_ignores_back_to_back(conn_with_brisk_booked):
    from datetime import datetime

    from heroes_api.bookings import overlapping_bookings

    conn = conn_with_brisk_booked

    assert overlapping_bookings(conn, datetime(2026, 9, 14, 12), datetime(2026, 9, 14, 14)) == []
