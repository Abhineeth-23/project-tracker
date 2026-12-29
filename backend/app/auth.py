import hashlib
import hmac
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import models
from .config import AUTH_SECRET, STAFF
from .database import get_db

STAFF_TTL = 12 * 3600
STUDENT_TTL = 7 * 24 * 3600
FILE_LINK_TTL = 300

_bearer = HTTPBearer(auto_error=False)


# --- Passwords ---
def hash_password(password: str) -> str:
    # bcrypt only reads the first 72 bytes
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


_DUMMY_HASH = hash_password("no such account")


def verify_student(user: Optional[models.User], password: str) -> bool:
    """Spend the same time whether or not the account exists."""
    ok = verify_password(password, user.passwordHash if user else _DUMMY_HASH)
    return ok and user is not None


# --- Tokens ---
def _fingerprint(credential: str) -> str:
    """Ties a token to the current password, so changing the password ends old sessions."""
    return hmac.new(AUTH_SECRET.encode(), credential.encode(), hashlib.sha256).hexdigest()[:16]


def _encode(claims: dict, ttl: int) -> str:
    return jwt.encode({**claims, "exp": int(time.time()) + ttl}, AUTH_SECRET, algorithm="HS256")


def _decode(token: str, kind: str) -> dict:
    try:
        claims = jwt.decode(token, AUTH_SECRET, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        claims = {}
    if claims.get("typ") != kind:
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    return claims


def staff_token(username: str) -> str:
    return _encode({"typ": "staff", "sub": username, "pw": _fingerprint(STAFF[username][0])}, STAFF_TTL)


def student_token(user: models.User) -> str:
    return _encode({"typ": "student", "sub": str(user.id), "pw": _fingerprint(user.passwordHash)}, STUDENT_TTL)


def file_ticket(mom_id: int) -> str:
    return _encode({"typ": "file", "sub": str(mom_id)}, FILE_LINK_TTL)


def check_file_ticket(ticket: str, mom_id: int) -> None:
    if _decode(ticket, "file").get("sub") != str(mom_id):
        raise HTTPException(status_code=403, detail="This link is for a different file.")


# --- Current user ---
@dataclass
class Principal:
    role: str  # admin | viewer | student
    name: str
    user: Optional[models.User] = None

    @property
    def is_staff(self) -> bool:
        return self.role in ("admin", "viewer")


def current_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer), db: Session = Depends(get_db)
) -> Principal:
    expired = HTTPException(status_code=401, detail="Session expired. Please log in again.")
    if not credentials:
        raise HTTPException(status_code=401, detail="Please log in.")
    try:
        kind = jwt.decode(credentials.credentials, options={"verify_signature": False}).get("typ")
    except jwt.PyJWTError:
        raise expired
    if kind not in ("staff", "student"):
        raise expired
    claims = _decode(credentials.credentials, kind)  # verifies the signature

    if kind == "staff":
        account = STAFF.get(claims["sub"])
        if not account or not hmac.compare_digest(claims["pw"], _fingerprint(account[0])):
            raise expired
        return Principal(role=account[1], name=account[2])

    user = db.get(models.User, int(claims["sub"]))
    if not user or not hmac.compare_digest(claims["pw"], _fingerprint(user.passwordHash)):
        raise expired
    return Principal(role="student", name=user.name, user=user)


def require_staff(principal: Principal = Depends(current_principal)) -> Principal:
    if not principal.is_staff:
        raise HTTPException(status_code=403, detail="Only administrators and viewers can do this.")
    return principal


def require_admin(principal: Principal = Depends(current_principal)) -> Principal:
    if principal.role != "admin":
        raise HTTPException(status_code=403, detail="Only the administrator can do this.")
    return principal


def require_student(principal: Principal = Depends(current_principal)) -> Principal:
    if not principal.user:
        raise HTTPException(status_code=403, detail="Only students can do this.")
    return principal


def membership_in(principal: Principal, project: models.Project) -> models.Membership:
    for m in principal.user.memberships if principal.user else []:
        if m.projectId == project.id and m.status == models.APPROVED:
            return m
    raise HTTPException(status_code=403, detail=f"You are not an approved member of {project.name}.")


def readable_project(
    company: Optional[str] = None,
    principal: Principal = Depends(current_principal),
    db: Session = Depends(get_db),
) -> models.Project:
    """The ?company= project, if the caller may read it."""
    project = models.get_project(db, company)
    if not principal.is_staff:
        membership_in(principal, project)
    return project


# --- Login throttling (per process) ---
# The address can be spoofed through X-Forwarded-For, so a looser per-account limit backs it up.
WINDOW = 15 * 60
PER_ADDRESS, PER_ACCOUNT = 10, 50
_failures: dict[str, list[float]] = defaultdict(list)


class LoginThrottle:
    def __init__(self, request: Request, account: str):
        account = account.strip().upper()
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        address = forwarded or (request.client.host if request.client else "")
        self.limits = {f"{address}|{account}": PER_ADDRESS, account: PER_ACCOUNT}

    def check(self) -> None:
        cutoff = time.time() - WINDOW
        for key, limit in self.limits.items():
            recent = [t for t in _failures.pop(key, []) if t > cutoff]
            if recent:
                _failures[key] = recent
            if len(recent) >= limit:
                raise HTTPException(status_code=429, detail="Too many failed attempts. Try again in 15 minutes.")

    def failed(self) -> None:
        for key in self.limits:
            _failures[key].append(time.time())

    def succeeded(self) -> None:
        for key in self.limits:
            _failures.pop(key, None)
