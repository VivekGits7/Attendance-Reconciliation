import asyncio
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import close_db_pool, create_db_pool  # noqa: E402
from scripts.create_admin import (  # noqa: E402
    AdminSetupError,
    clean_email,
    clean_name,
    clean_password,
    create_admin,
)

ADMINS = (
    ("TCG HR", "tcg.hr@gmail.com", "TCG_HR_ADMIN_PASSWORD"),
    ("Vivek Vishwakarma", "vivekvish0134@gmail.com", "VIVEK_ADMIN_PASSWORD"),
)


def read_password(email: str, environment_name: str) -> str:
    value = os.environ.get(environment_name)
    if value:
        return clean_password(value)
    first = getpass.getpass(f"Password for {email}: ")
    second = getpass.getpass(f"Repeat password for {email}: ")
    if first != second:
        raise AdminSetupError(f"Passwords do not match for {email}")
    return clean_password(first)


async def main() -> int:
    try:
        credentials = [
            (
                clean_email(email),
                clean_name(name),
                read_password(email, environment_name),
            )
            for name, email, environment_name in ADMINS
        ]
        await create_db_pool()
        try:
            for email, name, password in credentials:
                result = await create_admin(email, name, password, reset_password=True)
                print(f"{email}: {result}")
        finally:
            await close_db_pool()
    except AdminSetupError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
