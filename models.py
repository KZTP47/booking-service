from datetime import datetime
from typing import Literal
from pydantic import BaseModel



# Mallen för vad användaren får skicka in när den personen skapar en ny bokning.
# En sak som är viktigt för säkerheten: owner_id finns INTE med här, så ingen kan fejka någon annans ID (backend sätter alltid ägaren själv.)
class BookingCreate(BaseModel):
    resource_id: str
    start_time: datetime
    end_time: datetime



# Detta är mallen för vad man får skicka in när man ändrar en befintlig bokning.
class BookingUpdate(BaseModel):
    start_time: datetime
    end_time: datetime
    status: Literal["active", "cancelled"] = "active"



# Detta är den fullständiga bokningen som sparas i backend och skickas tillbaka som JSON.
class Booking(BaseModel):
    id: int
    resource_id: str
    owner_id: str
    owner_label: str
    start_time: datetime
    end_time: datetime
    status: Literal["active", "cancelled"] = "active"