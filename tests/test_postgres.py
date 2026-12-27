#importera massa grejer vi behöver
import os
import pytest
import db
from uuid import uuid4
from fastapi.testclient import TestClient
from main import app


# Här testar vi att PostgreSQL inte tillåter dubbelbokningar.
def test_postgres_double_booking_rejected(monkeypatch):

    # Vi kör bara testet mot vår särskilda testdatabas
    if os.getenv("DATABASE_URL") != "postgresql:///booking_test":
        pytest.skip("Testdatabasen är inte ansluten")

    # Vi använder våra påhittade testanvändare
    monkeypatch.setenv("ALLOW_DEV_TOKENS", "true")

    member1 = {"Authorization": "Bearer dev-member-1"}
    member2 = {"Authorization": "Bearer dev-member-2"}

    # Vi skapar ett unikt testrum för varje testkörning
    #UUID står för Universally Unique Identifier. genom att använda det minskar vi risken att gamla testbokningar påverkar
    room_id = str(uuid4())

    booking = {
        "resource_id": room_id,
        "start_time": "2027-02-01T10:00:00Z",
        "end_time": "2027-02-01T12:00:00Z",
    }

    with TestClient(app) as client:

        # Medlem 1 bokar rummmet
        first = client.post("/bookings", json=booking, headers=member1)
        assert first.status_code == 201

        # Vi kontrollerar att bokningen faktiskt sparades i PostgreSQL
        booking_id = first.json()["id"]
        saved = db.get_booking_db(booking_id)
        assert saved is not None
        assert saved.resource_id == room_id

        # Medlem 2 försöker boka samma rum samtidigt
        second = client.post("/bookings", json=booking, headers=member2)
        assert second.status_code == 409
        
        
# Här testar vi att en ombokning som krockar med en annan
# bokning nekas och att den ursprungliga bokningen finns kvar.
def test_postgres_update_overlap_rejected(monkeypatch):

    if os.getenv("DATABASE_URL") != "postgresql:///booking_test":
        pytest.skip("Testdatabasen är inte ansluten")

    monkeypatch.setenv("ALLOW_DEV_TOKENS", "true")

    member1 = {"Authorization": "Bearer dev-member-1"}
    member2 = {"Authorization": "Bearer dev-member-2"}

    room_id = str(uuid4())

    # Medlem 1 vill boka mellan 10 och 12
    booking1 = {
        "resource_id": room_id,
        "start_time": "2027-02-01T10:00:00Z",
        "end_time": "2027-02-01T12:00:00Z",
    }

    # Medlem 2 vill boka mellan 12 och 14
    booking2 = {
        "resource_id": room_id,
        "start_time": "2027-02-01T12:00:00Z",
        "end_time": "2027-02-01T14:00:00Z",
    }

    with TestClient(app) as client:

        # Båda bokningarna ska godkännas
        first = client.post("/bookings", json=booking1, headers=member1)
        assert first.status_code == 201

        second = client.post("/bookings", json=booking2, headers=member2)
        assert second.status_code == 201

        # Vi hämtar bokningen från databasen före ändringen
        booking_id = second.json()["id"]
        before = db.get_booking_db(booking_id)
        assert before is not None

        # Medlem 2 försöker flytta sin bokning till en upptagen tid
        change = {
            "start_time": "2027-02-01T11:00:00Z",
            "end_time": "2027-02-01T13:00:00Z",
        }

        result = client.put(
            f"/bookings/{booking_id}",
            json=change,
            headers=member2
        )

        # PostgreSQL ska neka ombokningen
        assert result.status_code == 409

        # Vi kontrollerar att originalbokningen är oförändrad
        after = db.get_booking_db(booking_id)
        assert after == before