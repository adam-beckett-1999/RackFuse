from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text


def test_existing_devices_migrate_with_polling_disabled(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    config = Config("alembic.ini")
    command.upgrade(config, "0006")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO managed_devices "
            "(name, host, port, kind, snmp_version, community_encrypted) "
            "VALUES ('Existing', '192.0.2.1', 161, 'ups', 'v2c', 'example')"
        ))
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.execute(text(
            "SELECT name, polling_enabled, poll_interval_seconds, poll_revision, last_check_source, "
            "measurements_enabled, measurements_at, measurements_status, measurements "
            "FROM managed_devices"
        )).one() == ("Existing", 0, 60, 0, None, 0, None, None, None)
    command.downgrade(config, "0006")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT name FROM managed_devices")).scalar_one() == "Existing"
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(managed_devices)"))}
        assert "polling_enabled" not in columns
    engine.dispose()
