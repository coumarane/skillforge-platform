"""The Alembic graph stays one linear chain, so two branches adding the same revision number fail CI."""

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_the_migration_graph_has_one_head_and_no_branches() -> None:
    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert script.get_heads() == [script.get_current_head()]
    revisions = list(script.walk_revisions())
    assert all(not isinstance(revision.down_revision, tuple) for revision in revisions)
    assert len({revision.revision for revision in revisions}) == len(revisions)
    numbers = [revision.revision.split("_", 1)[0] for revision in revisions]
    assert len(set(numbers)) == len(numbers), "two migrations share a number"
    assert revisions[-1].down_revision is None
