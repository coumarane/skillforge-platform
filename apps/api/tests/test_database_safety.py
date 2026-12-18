from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import make_url
from tests.database_safety import Target, require_container_mode, verify_connection


@pytest.mark.parametrize("mode", [None, "", "local", "postgresql://localhost/skillforge"])
def test_external_or_implicit_target_rejected(mode):
    with pytest.raises(RuntimeError):
        require_container_mode(mode)


@pytest.mark.parametrize("row", [("skillforge", "test", "123"), ("sf_unique", "postgres", "123"), ("sf_unique", "test", "other-server")])
def test_actual_connection_identity_must_match(row):
    url = "postgresql+psycopg://test:random@127.0.0.1:49123/sf_unique"
    connection = Mock(engine=SimpleNamespace(url=make_url(url)))
    connection.execute.return_value.one.return_value = row
    with pytest.raises(RuntimeError):
        verify_connection(connection, Target(url, "123"))


def test_changed_url_rejected_before_any_sql():
    connection = Mock(engine=SimpleNamespace(url=make_url("postgresql://localhost/skillforge")))
    with pytest.raises(RuntimeError):
        verify_connection(connection, Target("postgresql://localhost/sf_test", "123"))
    connection.execute.assert_not_called()
