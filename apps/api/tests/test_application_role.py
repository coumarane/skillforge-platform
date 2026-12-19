from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_migrations_do_not_contain_a_role_password():
    versions = ROOT / "alembic" / "versions"
    for path in versions.glob("*.py"):
        assert "PASSWORD" not in path.read_text().upper()
