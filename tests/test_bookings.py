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