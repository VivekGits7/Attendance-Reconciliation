import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import EmailStr, TypeAdapter, ValidationError  # noqa: E402

from app.auth.model import User  # noqa: E402
from app.auth.schemas import validate_password  # noqa: E402
from app.auth.service import hash_password  # noqa: E402
from app.database import close_db_pool, create_db_pool  # noqa: E402

PASSWORD_ENV = "ADMIN_PASSWORD"


class AdminSetupError(Exception):
    pass


def clean_email(value: str) -> str:
    try:
        return str(TypeAdapter(EmailStr).validate_python(value.strip())).lower()
    except ValidationError as error:
        raise AdminSetupError("Enter a valid email address") from error


def clean_name(value: str) -> str:
    name = " ".join(value.split())
    if not 2 <= len(name) <= 120:
        raise AdminSetupError("The name must be 2 to 120 characters")
    return name


def clean_password(value: str) -> str:
    if len(value) < 8:
        raise AdminSetupError("The password must be at least 8 characters")
    try:
        return validate_password(value)
    except ValueError as error:
        raise AdminSetupError(str(error)) from error


async def create_admin(email: str, name: str, password: str, reset_password: bool) -> str:
    existing = await User.find_by_email(email)
    if existing is not None:
        if not reset_password:
            raise AdminSetupError("That email already has an account, pass --reset-password")
        await existing.update_password(hash_password(password))
        return "Password updated for the existing HR admin"
    user = await User.create(name, email, hash_password(password))
    if user is None:
        raise AdminSetupError("Could not create the HR admin")
    return "HR admin created"


def read_password() -> str:
    from_env = os.environ.get(PASSWORD_ENV)
    if from_env:
        return from_env
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Repeat password: ")
    if first != second:
        raise AdminSetupError("The passwords do not match")
    return first


async def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or reset the single HR admin login")
    parser.add_argument("--email", required=True, help="Login email for the HR admin")
    parser.add_argument("--name", default="tcg hr", help="Display name for the HR admin")
    parser.add_argument(
        "--reset-password", action="store_true", help="Set a new password for an existing admin"
    )
    options = parser.parse_args(arguments)
    try:
        email = clean_email(options.email)
        name = clean_name(options.name)
        password = clean_password(read_password())
        await create_db_pool()
        try:
            print(await create_admin(email, name, password, options.reset_password))
        finally:
            await close_db_pool()
    except AdminSetupError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
