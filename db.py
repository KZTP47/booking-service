import os
import psycopg
from psycopg.rows import dict_row
from models import Booking, BookingCreate, BookingUpdate


# Vi läser databasadressen från datorn/klustret. 
#och är den tom så kör vi i minnet istället (t.ex. vid tester).
def _db_url() -> str:
    return os.getenv("DATABASE_URL", "")


def has_db() -> bool:
    return bool(_db_url())


def _connect():
    return psycopg.connect(_db_url(), row_factory=dict_row)


# Här skapar vi tabellen "bookings" i PostgreSQL automatiskt om den inte redan finns.
def init_db():
    if not has_db():
        return
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id SERIAL PRIMARY KEY,
                resource_id TEXT NOT NULL,
                owner_id TEXT NOT NULL,
                owner_label TEXT NOT NULL,
                start_time TIMESTAMPTZ NOT NULL,
                end_time TIMESTAMPTZ NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
            )
        """)
        
        # Aktiverar ett PostgreSQL-tillägg som vi behöver
        # för att kunna jämföra både rum och tidsintervall.
        #vårt mål är att undvika race conditions
        conn.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

        # Vi kontrollerar om regeln mot dubbelbokningar redan finns
        constraint = conn.execute("""
            SELECT 1
            FROM pg_constraint
            WHERE conname = 'bookings_no_overlap'
            AND conrelid = 'bookings'::regclass
        """).fetchone()

        # Om regeln saknas lägger vi till den
        if constraint is None:
            conn.execute("""
                ALTER TABLE bookings
                ADD CONSTRAINT bookings_no_overlap
                EXCLUDE USING gist (
                    resource_id WITH =,
                    tstzrange(start_time, end_time, '[)') WITH &&
                )
                WHERE (status = 'active')
            """)
        
        



# Här ser vi till att vi hämtar alla bokningar (för admin) eller bara en persons egna bokningar (för medlem).
def list_bookings_db(owner_id: str | None = None) -> list[Booking]:
    with _connect() as conn:
        if owner_id is None:
            rows = conn.execute("SELECT * FROM bookings ORDER BY id").fetchall()
        else:
            rows = conn.execute("SELECT * FROM bookings WHERE owner_id = %s ORDER BY id", (owner_id,)).fetchall()
    return [Booking(**r) for r in rows]


# Vi hämtar en bokning med rätt ID, eller None om den inte finns.
def get_booking_db(booking_id: int) -> Booking | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM bookings WHERE id = %s", (booking_id,)).fetchone()
    return Booking(**row) if row else None


# Här ser vi till att vi sparar en ny bokning i databasen och ger tillbaka den med sitt nya ID.
def create_booking_db(data: BookingCreate, owner_id: str, owner_label: str) -> Booking:
    with _connect() as conn:
        # Vi låser rummet medan bokningen sparas för att undvika deadlock
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 0))",
            (data.resource_id,),
        )
        row = conn.execute(
            """
            INSERT INTO bookings (resource_id, owner_id, owner_label, start_time, end_time, status)
            VALUES (%s, %s, %s, %s, %s, 'active')
            RETURNING *
            """,
            (data.resource_id, owner_id, owner_label, data.start_time, data.end_time),
        ).fetchone()
    return Booking(**row)


# Denna kodsnutt ändrar tid och status på en bokning i databasen.
def update_booking_db(booking_id: int, data: BookingUpdate) -> Booking | None:
    with _connect() as conn:
        # Vi hämtar rummets ID och låser samma rum vid ombokning
        conn.execute(
            """
            SELECT pg_advisory_xact_lock(hashtextextended(resource_id, 0))
            FROM bookings
            WHERE id = %s
            """,
            (booking_id,),
        )
        row = conn.execute(
            """
            UPDATE bookings
            SET start_time = %s, end_time = %s, status = %s
            WHERE id = %s
            RETURNING *
            """,
            (data.start_time, data.end_time, data.status, booking_id),
        ).fetchone()
    return Booking(**row) if row else None


# Det som händer här är att vi tar bort en bokning ur databasen och svarar True om den fanns och togs bort.
def delete_booking_db(booking_id: int) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM bookings WHERE id = %s", (booking_id,))
        return cur.rowcount > 0