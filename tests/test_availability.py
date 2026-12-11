import pytest


def book(client, client_id, hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00"):
    response = client.post(
        "/bookings",
        json={"client_id": client_id, "hero": hero, "start": start, "end": end, "mission": "Market patrol"},
    )
    assert response.status_code == 201
    return response.json()


def available(client, start, end):
    response = client.get("/heroes/available", params={"start": start, "end": end})
    assert response.status_code == 200
    return [hero["name"] for hero in response.json()]


@pytest.fixture
def second_client(client):
    response = client.post("/clients", json={"name": "Eastgate Traders", "plan": "Pro", "seats": 2})
    return response.json()


def test_with_no_bookings_every_day_hero_is_available_in_roster_order(client):
    response = client.get("/heroes/available", params={"start": "2026-09-14T10:00", "end": "2026-09-14T11:00"})

    assert response.status_code == 200
    roster = client.get("/heroes").json()
    expected = [hero for hero in roster if hero["name"] != "Late Shift"]
    assert response.json() == expected
    assert len(response.json()) == 14


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-09-14T10:00", "2026-09-14T11:00"),  # inside the booking
        ("2026-09-14T08:00", "2026-09-14T13:00"),  # surrounds the booking
        ("2026-09-14T11:00", "2026-09-14T14:00"),  # overlaps the end
        ("2026-09-14T08:00", "2026-09-14T10:00"),  # overlaps the start
        ("2026-09-14T09:00", "2026-09-14T12:00"),  # exactly the booking
    ],
)
def test_a_hero_with_an_overlapping_booking_is_not_available(client, harbour_council, start, end):
    book(client, harbour_council["id"], hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available(client, start, end)

    assert "Brisk" not in names
    assert "Findwell" in names


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-09-14T12:00", "2026-09-14T15:00"),  # starts when the booking ends
        ("2026-09-14T06:00", "2026-09-14T09:00"),  # ends when the booking starts
    ],
)
def test_back_to_back_windows_leave_the_hero_available(client, harbour_council, start, end):
    book(client, harbour_council["id"], hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00")

    assert "Brisk" in available(client, start, end)


def test_a_booking_on_another_day_does_not_block(client, harbour_council):
    book(client, harbour_council["id"], hero="Brisk", start="2026-09-15T09:00", end="2026-09-15T12:00")

    assert "Brisk" in available(client, "2026-09-14T09:00", "2026-09-14T12:00")


def test_another_heros_booking_does_not_affect_this_hero(client, harbour_council):
    book(client, harbour_council["id"], hero="Merge Lane", start="2026-09-14T09:00", end="2026-09-14T12:00")

    names = available(client, "2026-09-14T10:00", "2026-09-14T11:00")

    assert "Merge Lane" not in names
    assert "Brisk" in names


def test_a_booking_by_another_client_still_blocks_the_hero(client, harbour_council, second_client):
    book(client, second_client["id"], hero="Brisk", start="2026-09-14T09:00", end="2026-09-14T12:00")

    assert "Brisk" not in available(client, "2026-09-14T10:00", "2026-09-14T11:00")


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-09-14T23:00", "2026-09-15T07:00"),  # the whole shift
        ("2026-09-15T01:00", "2026-09-15T03:00"),  # after midnight
        ("2026-09-14T23:30", "2026-09-15T00:30"),  # across midnight
    ],
)
def test_late_shift_is_available_inside_his_hours(client, start, end):
    assert "Late Shift" in available(client, start, end)


@pytest.mark.parametrize(
    "start, end",
    [
        ("2026-09-14T10:00", "2026-09-14T11:00"),  # daytime
        ("2026-09-14T22:00", "2026-09-15T01:00"),  # starts before the shift
        ("2026-09-15T06:00", "2026-09-15T08:00"),  # ends after the shift
        ("2026-09-14T23:00", "2026-09-15T23:30"),  # longer than one shift
    ],
)
def test_late_shift_is_not_available_outside_his_hours(client, start, end):
    assert "Late Shift" not in available(client, start, end)


def test_late_shift_is_not_available_inside_his_hours_when_booked(client, harbour_council):
    book(client, harbour_council["id"], hero="Late Shift", start="2026-09-15T00:00", end="2026-09-15T02:00")

    assert "Late Shift" not in available(client, "2026-09-15T01:00", "2026-09-15T03:00")


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-09-14T10:00"},  # end missing
        {"start": "not a time", "end": "2026-09-14T11:00"},
        {"start": "2026-09-14T10:00", "end": "2026-09-14T10:00"},  # empty window
        {"start": "2026-09-14T11:00", "end": "2026-09-14T10:00"},  # ends before it starts
    ],
)
def test_an_invalid_window_returns_422(client, params):
    response = client.get("/heroes/available", params=params)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-09-14T10:00Z", "end": "2026-09-14T11:00Z"},
        {"start": "2026-09-14T10:00+01:00", "end": "2026-09-14T11:00+01:00"},
        {"start": "2026-09-14T10:00Z", "end": "2026-09-14T11:00"},  # mixed
        {"start": "2026-09-14T23:30Z", "end": "2026-09-15T00:30Z"},  # inside Late Shift's hours
    ],
)
def test_a_window_with_a_timezone_offset_returns_422(client, harbour_council, params):
    book(client, harbour_council["id"])

    response = client.get("/heroes/available", params=params)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"start": "2026-09-14T12:00:10", "end": "2026-09-14T13:00"},
        {"start": "2026-09-14T12:00", "end": "2026-09-14T13:00:00.5"},
    ],
)
def test_a_window_with_seconds_returns_422(client, params):
    response = client.get("/heroes/available", params=params)

    assert response.status_code == 422
