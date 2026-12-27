import os
os.environ["ALLOW_DEV_TOKENS"] = "true"
from fastapi.testclient import TestClient
from main import app, reset_store

client = TestClient(app)

VALID_BOOKING = {
    "resource_id": "1",
    "start_time": "2026-12-20T10:00:00Z",
    "end_time": "2026-12-20T12:00:00Z",
}


# Denna testar att /health svarar 200 även utan inloggning.
def test_health():
    reset_store()
    res = client.get("/health")
    assert res.status_code == 200


# Här testar vi att oinloggade nekas (401) när de försöker hämta bokningar.
def test_bookings_requires_login():
    reset_store()
    res = client.get("/bookings")
    assert res.status_code == 401


#===============================
# här är IDOR-testet: 
# 1) medlem 1 skapar en bokning
# 2) sen testar vi att medlem 2 nekas (403) (både från att se och radera den.)
def test_member_cannot_access_others_booking():
    reset_store()
    created = client.post("/bookings", json=VALID_BOOKING, headers={"Authorization": "Bearer dev-member-1"})
    assert created.status_code == 201
    booking_id = created.json()["id"]

    # Medlem 2 får inte se eller ta bort medlem 1:s bokning
    assert client.get(f"/bookings/{booking_id}", headers={"Authorization": "Bearer dev-member-2"}).status_code == 403
    assert client.delete(f"/bookings/{booking_id}", headers={"Authorization": "Bearer dev-member-2"}).status_code == 403
    assert client.get("/bookings", headers={"Authorization": "Bearer dev-member-2"}).json() == []


# Här testas det att admin faktiskt får se och ta bort någon annans bokning.
def test_admin_can_manage_any_booking():
    reset_store()
    created = client.post("/bookings", json=VALID_BOOKING, headers={"Authorization": "Bearer dev-member-1"})
    booking_id = created.json()["id"]

    assert len(client.get("/bookings", headers={"Authorization": "Bearer dev-admin"}).json()) == 1
    assert client.delete(f"/bookings/{booking_id}", headers={"Authorization": "Bearer dev-admin"}).status_code == 204


# Här testar vi att bokning med sluttid före starttid stoppas med 400. (för det är en ologisk bokning som är omöjligt i verkligheten)
def test_invalid_time_range_rejected():
    reset_store()
    bad = {
        "resource_id": "1",
        "start_time": "2026-12-20T14:00:00Z",
        "end_time": "2026-12-20T12:00:00Z",
    }
    res = client.post("/bookings", json=bad, headers={"Authorization": "Bearer dev-member-1"})
    assert res.status_code == 400
    
    

# Här testar vi att två personer inte kan boka samma rum samtidigt. Som vanligt, vi designar testerna innan själva funktionen för att hålla oss till principerna bakom:
# TDD (Test Driven Development) skriver vi testet innan vi implementerar funktionaliteten
def test_double_booking_rejected(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    reset_store()

    # Medlem 1 bokar rummet
    first = client.post(
        "/bookings",
        json=VALID_BOOKING,
        headers={"Authorization": "Bearer dev-member-1"}
    )
    assert first.status_code == 201

    # Medlem 2 försöker boka samma rum vid samma tid
    second = client.post(
        "/bookings",
        json=VALID_BOOKING,
        headers={"Authorization": "Bearer dev-member-2"}
    )
    assert second.status_code == 409
    


# Här testar vi att en användare inte kan ändra sin bokning
# till en tid då rummet redan är bokat av någon annan.
def test_update_booking_overlap_rejected(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    reset_store()

    # Vi skapar två testanvändare
    member1 = {"Authorization": "Bearer dev-member-1"}
    member2 = {"Authorization": "Bearer dev-member-2"}

    # Medlem 1 bokar rummet mellan 10 och 12
    first = client.post("/bookings", json=VALID_BOOKING, headers=member1)
    assert first.status_code == 201

    # Medlem 2 bokar samma rum mellan 12 och 14
    later = {
        "resource_id": "1",
        "start_time": "2026-12-20T12:00:00Z",
        "end_time": "2026-12-20T14:00:00Z",
    }

    second = client.post("/bookings", json=later, headers=member2)
    assert second.status_code == 201

    # Vi hämtar ID för medlem 2:s bokning
    booking_id = second.json()["id"]

    # Medlem 2 försöker ändra sin bokning till mellan 11 och 13
    change = {
        "start_time": "2026-12-20T11:00:00Z",
        "end_time": "2026-12-20T13:00:00Z",
    }

    result = client.put(
        f"/bookings/{booking_id}",
        json=change,
        headers=member2
    )

    # Ombokningen ska nekas eftersom tiderna överlappar
    assert result.status_code == 409