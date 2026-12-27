# Laddar in FastAPI (verktyget vi bygger vår webbserver med).
#laddar också in lite annat som vi behöver
from psycopg.errors import ExclusionViolation
from fastapi.responses import JSONResponse
from datetime import datetime
from contextlib import asynccontextmanager
import db
import os
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, FastAPI, HTTPException, Response
from auth import AuthUser, get_current_user
from models import Booking, BookingCreate, BookingUpdate


# Skapar själva webbappen/växeln som tar emot anrop (sammma roll som mux i Go).
# Körs automatiskt när servern startar och skapar databastabellen om den inte finns.
@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield

app = FastAPI(title="Booking Service", lifespan=lifespan)
# Här fångar vi felet som PostgreSQL skickar
# när någon försöker dubbelboka ett rum.
@app.exception_handler(ExclusionViolation)
async def handle_booking_conflict(request, exc):

    # Vi kontrollerar att det är just vår regel för dubbelbokningar
    if exc.diag.constraint_name != "bookings_no_overlap":
        raise exc

    # Vi skickar tillbaka ett begripligt felmeddelande till användaren
    return JSONResponse(
        status_code=409,
        content={"detail": "Rummet är redan bokat den tiden"}
    )
# CORS-skydd
#den tillåter bara vår egen frontend att anropa detta API.
cors_origin = os.getenv("CORS_ORIGIN", "http://localhost:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[cors_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Tillfällig lista i minnet innan vi kopplar in PostgreSQL.
bookings: list[Booking] = []
next_id = 1

# Här kontrollerar vi om rummet är ledigt under den önskade tiden.
def ensure_room_available(
    resource_id: str,
    start_time: datetime,
    end_time: datetime,
    exclude_booking_id: int | None = None,
) -> None:

    # Vi går igenom alla befintliga bokningar
    for existing in bookings:
        
        # Vi hoppar över den bokning som vi själva håller på att ändra
        if existing.id == exclude_booking_id:
            continue

        # Vi kontrollerar om samma rum redan är bokat under den valda tiden
        if (
            existing.resource_id == resource_id
            and existing.status == "active"
            and start_time < existing.end_time
            and end_time > existing.start_time
        ):
            raise HTTPException(
                status_code=409,
                detail="Rummet är redan bokat den tiden"
            )


# När någon besöker /health (med GET) så körs funktionen nedan och skickar tillbaka {"status": "ok"} som JSON.
@app.get("/health")
def health():
    return {"status": "ok"}
    

#================================
 
# Hämtar bokningar
# admin ser ALLA 
# vanlig medlem ser bara SINA EGNA.
@app.get("/bookings", response_model=list[Booking])
def list_bookings(user: AuthUser = Depends(get_current_user)):
    if db.has_db():
        return db.list_bookings_db(None if user.role == "admin" else user.id)
    if user.role == "admin":
        return bookings
    return [b for b in bookings if b.owner_id == user.id]

#================================
# Skapar en ny bokning: 
#1)kollar att sluttid är efter starttid (400) (så att vi inte kan göra ologiska eller helt omöjliga bokningar) 
#2)och sätter allltid ägaren från inloggat pass. (servern fyller i owner_id från passet, så att ingen kan fuska och boka något i någon annans namn )
@app.post("/bookings", response_model=Booking, status_code=201)
def create_booking(data: BookingCreate, user: AuthUser = Depends(get_current_user)):
    global next_id
    if data.end_time <= data.start_time:
        raise HTTPException(status_code=400, detail="end_time måste vara efter start_time")
    if db.has_db():
        return db.create_booking_db(data, user.id, user.label)
     
    ensure_room_available(data.resource_id, data.start_time, data.end_time)

    booking = Booking(
        id=next_id,
        resource_id=data.resource_id,
        owner_id=user.id,
        owner_label=user.label,
        start_time=data.start_time,
        end_time=data.end_time,
    )
    next_id += 1
    bookings.append(booking)
    return booking
    
    
#================================   
# IDOR-skyddet
# bara bokningens ägare eller en admin får komma åt bokningen
# annars får man en 403 (= åtkomst nekad).
def check_owner_or_admin(booking: Booking, user: AuthUser):
    if user.role != "admin" and booking.owner_id != user.id:
        raise HTTPException(status_code=403, detail="åtkomst nekad")


# Hämtar en enskild bokning: 
#den hittar rätt bokning (annars får man 404) 
#och sen kollar den IDOR-skyddet (annars får man 403).
@app.get("/bookings/{booking_id}", response_model=Booking)
def get_booking(booking_id: int, user: AuthUser = Depends(get_current_user)):
    if db.has_db():
        b = db.get_booking_db(booking_id)
        if not b:
            raise HTTPException(status_code=404, detail="bokning hittades inte")
        check_owner_or_admin(b, user)
        return b
    for b in bookings:
        if b.id == booking_id:
            check_owner_or_admin(b, user)
            return b
    raise HTTPException(status_code=404, detail="bokning hittades inte")


# Tar bort/avbokar en bokning
#för att bara ägaren eller admin får ta bort (annars får man 403), sen svarar den 204 när den är borta.
@app.delete("/bookings/{booking_id}", status_code=204)
def delete_booking(booking_id: int, user: AuthUser = Depends(get_current_user)):
    if db.has_db():
        b = db.get_booking_db(booking_id)
        if not b:
            raise HTTPException(status_code=404, detail="bokning hittades inte")
        check_owner_or_admin(b, user)
        db.delete_booking_db(booking_id)
        return Response(status_code=204)
    for i, b in enumerate(bookings):
        if b.id == booking_id:
            check_owner_or_admin(b, user)
            bookings.pop(i)
            return Response(status_code=204)
    raise HTTPException(status_code=404, detail="bokning hittades inte")
    
    
    
    

#================================
#Ändrar en bokning: den kollar att sluttid är efter starttid (400)
#den kollar IDOR-skyddet (403) och uppdaterar bokningen.
@app.put("/bookings/{booking_id}", response_model=Booking)
def update_booking(booking_id: int, data: BookingUpdate, user: AuthUser = Depends(get_current_user)):
    if data.end_time <= data.start_time:
        raise HTTPException(status_code=400, detail="end_time måste vara efter start_time")
    if db.has_db():
        b = db.get_booking_db(booking_id)
        if not b:
            raise HTTPException(status_code=404, detail="bokning hittades inte")
        check_owner_or_admin(b, user)
        return db.update_booking_db(booking_id, data)

    for i, b in enumerate(bookings):
        if b.id == booking_id:
            check_owner_or_admin(b, user)
            updated = b.model_copy(update=data.model_dump())
            
            # Vi kontrollerar att den nya tiden är ledig om bokningen är aktiv
            if updated.status == "active":
                ensure_room_available(
                    updated.resource_id,
                    updated.start_time,
                    updated.end_time,
                    exclude_booking_id=updated.id,
                )
                
                
            bookings[i] = updated
            return updated
    raise HTTPException(status_code=404, detail="bokning hittades inte")


# Detta är en hjälpfunktion för testerna
#den tömmer listan så varje automatiskt test börjar med ett tomt blad (så att testerna inte blöder in i varandra).
def reset_store():
    global next_id
    bookings.clear()
    next_id = 1