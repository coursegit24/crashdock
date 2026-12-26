import os

import pytest


@pytest.fixture(scope="session")
def url():
    # A separate variable, so tests can never wipe a working database.
    value = os.getenv("TEST_DATABASE_URL")
    if not value:
        if os.getenv("CI"):
            pytest.fail("CI must run the database tests")
        pytest.skip("Set TEST_DATABASE_URL to an empty Postgres database to run the service tests")
    import psycopg

    from crashdock.store import migrate
    with psycopg.connect(value, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE")
        c.execute("CREATE SCHEMA public")
    assert migrate(value) == ["001_init.sql", "002_packs.sql"] and migrate(value) == []
    return value


@pytest.fixture
def db(url):
    import psycopg
    with psycopg.connect(url) as c:
        c.execute("TRUNCATE api_keys CASCADE")
    return url
