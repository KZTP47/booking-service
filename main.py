# Laddar in FastAPI (verktyget vi bygger vår webbserver med).
from fastapi import FastAPI

# Skapar själva webbappen/växeln som tar emot anrop (sammma roll som mux i Go).
app = FastAPI(title="Booking Service")


# När någon besöker /health (med GET) så körs funktionen nedan och skickar tillbaka {"status": "ok"} som JSON.
@app.get("/health")
def health():
    return {"status": "ok"}