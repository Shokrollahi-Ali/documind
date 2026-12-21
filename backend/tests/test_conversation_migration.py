from io import StringIO
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from documind.db.base import Base


def test_history_migration_is_the_single_head_and_generates_postgres_ddl() -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "migrations"))
    scripts = ScriptDirectory.from_config(config)
    assert len(scripts.get_heads()) == 1
    revision = scripts.get_revision("6e9c2a4b7d10")
    assert revision is not None
    assert revision.revision == "6e9c2a4b7d10"
    assert isinstance(revision.down_revision, str)
    assert scripts.get_revision(revision.down_revision) is not None
    output = StringIO()
    context = MigrationContext.configure(
        dialect_name="postgresql",
        opts={"as_sql": True, "output_buffer": output, "target_metadata": Base.metadata},
    )
    with Operations.context(context):
        revision.module.upgrade()
    sql = output.getvalue()
    assert "CREATE TABLE conversation_messages" in sql
    assert "CREATE TABLE conversation_citations" in sql
    assert "CREATE TABLE conversations" not in sql
    assert "UNIQUE (document_id, position)" in sql
    assert "REFERENCES documents (id) ON DELETE CASCADE" in sql
    assert "REFERENCES conversation_messages (id) ON DELETE CASCADE" in sql
    assert "CHECK (role IN ('user', 'assistant'))" in sql
    output.truncate(0)
    output.seek(0)
    with Operations.context(context):
        revision.module.downgrade()
    assert output.getvalue().index("DROP TABLE conversation_citations") < output.getvalue().index(
        "DROP TABLE conversation_messages"
    )
