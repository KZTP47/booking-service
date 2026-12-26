from dataclasses import dataclass
from fastapi import Header, HTTPException

# Detta är mallen för en inloggad användare
@dataclass
class AuthUser:
    id: str
    label: str
    role: str


# Tillfälliga låtsas-pass för lokal testning innan vi kopplar in riktiga Auth0.
# Vi har TVÅ olika medlemmar så vi kan testa IDOR-skyddet (att medlem 1 inte kommer åt medlem 2:s bokningar).
DEV_TOKENS = {
    "dev-admin": AuthUser(id="test-admin-1", label="test-admin", role="admin"),
    "dev-member-1": AuthUser(id="test-member-1", label="test-medlem-1", role="member"),
    "dev-member-2": AuthUser(id="test-member-2", label="test-medlem-2", role="member"),
}




# Vår dörrvakt i Python
#den plockar ut "Bearer ..." ur Authorization-headern och kollar om passet finns i DEV_TOKENS.
# och om det saknas (dvs passet saknas) eller det är ogiltigt kastar den direkt felet 401 (inloggning krävs / ogiltig token).
# Annars skickar den tillbaka rätt AuthUser till endpointen.
def get_current_user(authorization: str | None = Header(default=None)) -> AuthUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="inloggning krävs")
    token = authorization.removeprefix("Bearer ")
    user = DEV_TOKENS.get(token)
    if not user:
        raise HTTPException(status_code=401, detail="ogiltig token")
    return user