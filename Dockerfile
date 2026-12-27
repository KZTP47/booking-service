# en slim/liten Python-image
FROM python:3.13-slim

# Vi skapar en vanlig användare så containern inte kör som root (till DevSecOps syften).
RUN useradd -u 10001 -m appuser
WORKDIR /app

# Installera paketen från vår s.k. inköpslistan (dvs requirements.txt) först, så att Docker kan cacha detta lager.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Kopiera in appkoden och byt till den icke-privilegierade användaren.
COPY main.py auth.py models.py db.py ./
USER 10001

EXPOSE 8082
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8082"]