import os
from dataclasses import dataclass
from fastapi import Header, HTTPException
import jwt


AUTH0_DOMAIN = os.getenv("AUTH0_DOMAIN", "dev-d0wex667ljj5t46t.eu.auth0.com")
AUTH0_AUDIENCE = os.getenv("AUTH0_AUDIENCE", "https://api.bokningsportalen.local")
CLAIM_NS = "https://bokningsportalen.local"

# Hämtar och cachar Auth0:s publika nycklar för att kontrollera JWT-signaturen.
_jwks_client = jwt.PyJWKClient(f"https://{AUTH0_DOMAIN}/.well-known/jwks.json")
#===============================================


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
    
    
    
#===============================================
#Notera:(låtsas-tokens funkar nu BARA i tester; annars kollar vi riktig Auth0 JWT-signatur)
#===============================================
    if os.getenv("ALLOW_DEV_TOKENS") == "true" and token in DEV_TOKENS:
        return DEV_TOKENS[token]

    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=AUTH0_AUDIENCE,
            issuer=f"https://{AUTH0_DOMAIN}/",
        )
    except Exception:
        raise HTTPException(status_code=401, detail="ogiltig token")

    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=401, detail="ogiltig token")

    return AuthUser(
        id=sub,
        label=payload.get(f"{CLAIM_NS}/email") or sub,
        role=payload.get(f"{CLAIM_NS}/role", "member"),
    )
#===============================================