import asyncpg
import pytest

from app.auth.model import User
from app.auth.service import verify_password
from scripts import create_admin as script


class TestValidation:
    def test_clean_email_lowercases_and_validates(self) -> None:
        assert script.clean_email(" TCG.HR@Example.com ") == "tcg.hr@example.com"
        with pytest.raises(script.AdminSetupError):
            script.clean_email("not-an-email")

    def test_clean_name_collapses_spaces_and_checks_length(self) -> None:
        assert script.clean_name("  tcg   hr ") == "tcg hr"
        with pytest.raises(script.AdminSetupError):
            script.clean_name("x")

    @pytest.mark.parametrize(
        "password",
        ["Short1", "alllowercase1", "NoDigitsHere"],
        ids=["short", "no_upper", "no_digit"],
    )
    def test_clean_password_rejects_weak_passwords(self, password: str) -> None:
        with pytest.raises(script.AdminSetupError):
            script.clean_password(password)

    def test_read_password_prefers_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(script.PASSWORD_ENV, "FromEnv123")

        assert script.read_password() == "FromEnv123"

    def test_read_password_prompts_twice(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv(script.PASSWORD_ENV, raising=False)
        answers = iter(["Typed1234A", "Different1A", "Typed1234A", "Typed1234A"])
        monkeypatch.setattr(script.getpass, "getpass", lambda prompt: next(answers))

        with pytest.raises(script.AdminSetupError):
            script.read_password()
        assert script.read_password() == "Typed1234A"


class TestCreateAdmin:
    async def test_creates_active_admin(self, db_conn: asyncpg.Connection) -> None:
        message = await script.create_admin("tcg.hr@example.com", "tcg hr", "SecurePass123", False)

        user = await User.find_by_email("tcg.hr@example.com")
        assert message == "HR admin created"
        assert user is not None
        assert user.is_active is True
        assert verify_password("SecurePass123", str(user.password_hash))

    async def test_existing_admin_needs_reset_flag(self, db_conn: asyncpg.Connection) -> None:
        await script.create_admin("tcg.hr@example.com", "tcg hr", "SecurePass123", False)

        with pytest.raises(script.AdminSetupError):
            await script.create_admin("tcg.hr@example.com", "tcg hr", "OtherPass123", False)

        message = await script.create_admin("tcg.hr@example.com", "tcg hr", "OtherPass123", True)
        user = await User.find_by_email("tcg.hr@example.com")
        assert message == "Password updated for the existing HR admin"
        assert user is not None
        assert verify_password("OtherPass123", str(user.password_hash))

    async def test_main_creates_admin_from_arguments(
        self,
        db_conn: asyncpg.Connection,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv(script.PASSWORD_ENV, "SecurePass123")

        code = await script.main(["--email", "admin@example.com", "--name", "Portal Admin"])

        assert code == 0
        assert "HR admin created" in capsys.readouterr().out
        row = await db_conn.fetchrow(
            "SELECT full_name, is_active FROM users WHERE email = 'admin@example.com'"
        )
        assert (row["full_name"], row["is_active"]) == ("Portal Admin", True)

    async def test_main_reports_errors(
        self,
        db_conn: asyncpg.Connection,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv(script.PASSWORD_ENV, "weak")

        code = await script.main(["--email", "admin@example.com"])

        assert code == 1
        assert "Error:" in capsys.readouterr().err
