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