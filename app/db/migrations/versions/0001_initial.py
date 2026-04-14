"""Initial baseline schema."""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "telegram_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("username", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("text_content", sa.Text(), nullable=False, server_default=""),
        sa.Column("raw_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("telegram_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("chat_id", "message_id", name="uq_chat_message"),
    )
    op.create_index("ix_telegram_messages_chat_id", "telegram_messages", ["chat_id"])
    op.create_index("ix_telegram_messages_message_id", "telegram_messages", ["message_id"])
    op.create_index(
        "ix_telegram_messages_message_thread_id", "telegram_messages", ["message_thread_id"]
    )
    op.create_index(
        "ix_telegram_messages_telegram_created_at", "telegram_messages", ["telegram_created_at"]
    )

    op.create_table(
        "telegram_message_archives",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("message_row_id", sa.Integer(), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("archived_text_content", sa.Text(), nullable=False, server_default=""),
        sa.Column("archived_raw_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_telegram_message_archives_message_row_id",
        "telegram_message_archives",
        ["message_row_id"],
    )
    op.create_index(
        "ix_telegram_message_archives_chat_id", "telegram_message_archives", ["chat_id"]
    )
    op.create_index(
        "ix_telegram_message_archives_message_id",
        "telegram_message_archives",
        ["message_id"],
    )

    op.create_table(
        "bot_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("requested_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("requested_window", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("output_file_path", sa.String(length=1024), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bot_runs_action", "bot_runs", ["action"])
    op.create_index("ix_bot_runs_chat_id", "bot_runs", ["chat_id"])
    op.create_index("ix_bot_runs_message_thread_id", "bot_runs", ["message_thread_id"])
    op.create_index("ix_bot_runs_status", "bot_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_bot_runs_status", table_name="bot_runs")
    op.drop_index("ix_bot_runs_message_thread_id", table_name="bot_runs")
    op.drop_index("ix_bot_runs_chat_id", table_name="bot_runs")
    op.drop_index("ix_bot_runs_action", table_name="bot_runs")
    op.drop_table("bot_runs")

    op.drop_index("ix_telegram_message_archives_message_id", table_name="telegram_message_archives")
    op.drop_index("ix_telegram_message_archives_chat_id", table_name="telegram_message_archives")
    op.drop_index(
        "ix_telegram_message_archives_message_row_id", table_name="telegram_message_archives"
    )
    op.drop_table("telegram_message_archives")

    op.drop_index("ix_telegram_messages_telegram_created_at", table_name="telegram_messages")
    op.drop_index("ix_telegram_messages_message_thread_id", table_name="telegram_messages")
    op.drop_index("ix_telegram_messages_message_id", table_name="telegram_messages")
    op.drop_index("ix_telegram_messages_chat_id", table_name="telegram_messages")
    op.drop_table("telegram_messages")
