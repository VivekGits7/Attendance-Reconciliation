import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.auth.model import RevokedToken, User
from app.config import settings
from app.error import UnauthorizedException

password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login")


def hash_password(password: str) -> str:
    return password_context.hash(password.encode("utf-8")[:72].decode("utf-8", errors="ignore"))


def verify_password(password: str, password_hash: str) -> bool:
    truncated = password.encode("utf-8")[:72].decode("utf-8", errors="ignore")
    return password_context.verify(truncated, password_hash)


def create_access_token(user: User) -> str:
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user.email),
        "user_id": str(user.user_id),
        "jti": str(uuid.uuid4()),
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, object]:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except JWTError as error:
        raise UnauthorizedException("Invalid or expired access token") from error
    if not payload.get("sub") or not payload.get("jti") or not payload.get("user_id"):
        raise UnauthorizedException("Invalid access token")
    return payload


async def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    payload = decode_access_token(token)
    jti = str(payload["jti"])
    if await RevokedToken.is_revoked(jti):
        raise UnauthorizedException("Token has been revoked")
    user = await User.find_by_id(str(payload["user_id"]))
    if not user or not user.is_active:
        raise UnauthorizedException("User account is unavailable")
    return user


async def revoke_access_token(token: str) -> None:
    payload = decode_access_token(token)
    expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=UTC)
    await RevokedToken.revoke(str(payload["jti"]), expires_at)
