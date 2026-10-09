import uuid
from datetime import datetime

from app.database import execute_command, execute_command_with_return, execute_query_one


class User:
    def __init__(self, **kwargs: object) -> None:
        self.user_id = kwargs.get("user_id")
        self.full_name = kwargs.get("full_name")
        self.email = kwargs.get("email")
        self.password_hash = kwargs.get("password_hash")
        self.is_active = kwargs.get("is_active", True)
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_id(cls, user_id: str | uuid.UUID) -> "User | None":
        query = "SELECT * FROM users WHERE user_id = $1"
        identifier = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(user_id)
        result = await execute_query_one(query, identifier)
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_by_email(cls, email: str) -> "User | None":
        query = "SELECT * FROM users WHERE lower(email) = lower($1)"
        result = await execute_query_one(query, email.strip())
        return cls(**dict(result)) if result else None

    @classmethod
    async def create(cls, full_name: str, email: str, password_hash: str) -> "User | None":
        # SQL
        query = """
            INSERT INTO users (user_id, full_name, email, password_hash)
            VALUES ($1, $2, lower($3), $4)
            RETURNING *
        """
        result = await execute_command_with_return(
            query, uuid.uuid4(), full_name, email.strip(), password_hash
        )
        return cls(**dict(result)) if result else None

    async def update_password(self, password_hash: str) -> None:
        await execute_command(
            "UPDATE users SET password_hash = $2, updated_at = NOW() WHERE user_id = $1",
            self.user_id,
            password_hash,
        )
        self.password_hash = password_hash

    async def save(self) -> bool:
        await execute_command(
            "UPDATE users SET full_name = $2, updated_at = NOW() WHERE user_id = $1",
            self.user_id,
            self.full_name,
        )
        return True

    async def delete(self) -> bool:
        await execute_command("DELETE FROM users WHERE user_id = $1", self.user_id)
        return True

    def to_dict(self) -> dict[str, object]:
        return {
            "user_id": str(self.user_id),
            "full_name": self.full_name,
            "email": self.email,
            "password_hash": self.password_hash,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_public_dict(self) -> dict[str, object]:
        return {
            "user_id": str(self.user_id),
            "full_name": self.full_name,
            "email": self.email,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else "",
            "updated_at": self.updated_at.isoformat() if self.updated_at else "",
        }


class RevokedToken:
    @classmethod
    async def revoke(cls, jti: str, expires_at: datetime) -> None:
        # SQL
        query = """
            INSERT INTO revoked_tokens (revoked_token_id, jti, expires_at)
            VALUES ($1, $2, $3)
            ON CONFLICT (jti) DO NOTHING
        """
        await execute_command(query, uuid.uuid4(), jti, expires_at)

    @classmethod
    async def is_revoked(cls, jti: str) -> bool:
        result = await execute_query_one(
            "SELECT 1 FROM revoked_tokens WHERE jti = $1 AND expires_at > NOW()", jti
        )
        return result is not None

    @classmethod
    async def cleanup_expired(cls) -> None:
        await execute_command("DELETE FROM revoked_tokens WHERE expires_at <= NOW()")
