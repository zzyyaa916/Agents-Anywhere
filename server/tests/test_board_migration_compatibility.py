"""Retain v2_72 compatibility without retiring potentially deployed migrations."""
import asyncio

import pytest
from sqlalchemy import create_engine, inspect, text
from test_database_migrations import _sync_url

from agent_server.infra.db.migrations import (
    CURRENT_SCHEMA_REVISION,
    DatabaseMigrationError,
    UnversionedDatabase,
    classify_database,
    upgrade_database,
)


@pytest.mark.parametrize('missing,expected', [
    ((), UnversionedDatabase('v2', 'v2_72')),
    (('skillsmp_cache',), UnversionedDatabase('unknown')),
    (('device_system_cache', 'server_backups', 'session_ui_defaults'), UnversionedDatabase('unknown')),
    (('server_backups',), UnversionedDatabase('unknown')),
])
def test_historical_v72_unversioned_classification(fresh_database_url, missing, expected):
    url = fresh_database_url
    upgrade_database(db_url=url, revision='v2_72')
    engine = create_engine(_sync_url(url))
    try:
        with engine.begin() as conn:
            conn.execute(text('DROP TABLE alembic_version'))
            for table in missing:
                conn.execute(text(f'DROP TABLE {table}'))
        assert asyncio.run(classify_database(url)) == expected
        if expected.kind == 'unknown':
            with pytest.raises(DatabaseMigrationError):
                upgrade_database(db_url=url)
            assert 'alembic_version' not in inspect(engine).get_table_names()
        else:
            upgrade_database(db_url=url)
            with engine.connect() as conn:
                assert conn.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == CURRENT_SCHEMA_REVISION
    finally:
        engine.dispose()
