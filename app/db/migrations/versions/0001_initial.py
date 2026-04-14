"""Initial migration — create all 4 tables with required indexes."""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── telegram_messages ──────────────────────────────────────────────
    op.create_table(
        "telegram_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("chat_title", sa.String(length=255), nullable=True),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("thread_title", sa.String(length=255), nullable=True),
        sa.Column("from_user_id", sa.BigInteger(), nullable=True),
        sa.Column("from_username", sa.String(length=255), nullable=True),
        sa.Column("from_display_name", sa.String(length=255), nullable=False),
        sa.Column("text_content", sa.Text(), nullable=True),
        sa.Column("has_media", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("media_kind", sa.String(length=50), nullable=True),
        sa.Column("media_filename", sa.String(length=255), nullable=True),
        sa.Column(
            "telegram_created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("telegram_edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("raw_json", sa.JSON(), nullable=True),
        sa.UniqueConstraint("chat_id", "message_id", name="uq_telegram_messages_chat_message"),
    )
    op.create_index("ix_telegram_messages_chat_id", "telegram_messages", ["chat_id"])
    op.create_index(
        "ix_telegram_messages_chat_thread_created",
        "telegram_messages",
        ["chat_id", "message_thread_id", "telegram_created_at"],
    )

    # ── telegram_message_versions ──────────────────────────────────────
    op.create_table(
        "telegram_message_versions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("text_content", sa.Text(), nullable=True),
        sa.Column("raw_json", sa.JSON(), nullable=True),
        sa.Column(
            "archived_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("source_event_type", sa.String(length=20), nullable=False),
    )
    op.create_index(
        "ix_telegram_message_versions_chat_message",
        "telegram_message_versions",
        ["chat_id", "message_id"],
    )

    # ── artifact_runs ──────────────────────────────────────────────────
    op.create_table(
        "artifact_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_thread_id", sa.BigInteger(), nullable=True),
        sa.Column("requested_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("trigger_message_id", sa.BigInteger(), nullable=True),
        sa.Column("reply_message_id", sa.BigInteger(), nullable=True),
        sa.Column("range_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("range_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timezone_name", sa.String(length=50), nullable=True),
        sa.Column("topic_slug", sa.String(length=255), nullable=True),
        sa.Column("artifact_path", sa.String(length=512), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # ── summary_chunks ─────────────────────────────────────────────────
    op.create_table(
        "summary_chunks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "artifact_run_id",
            sa.Integer(),
            sa.ForeignKey("artifact_runs.id"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("range_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("range_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("input_path", sa.String(length=512), nullable=True),
        sa.Column("output_path", sa.String(length=512), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("error_message", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("summary_chunks")
    op.drop_table("artifact_runs")
    op.drop_index(
        "ix_telegram_message_versions_chat_message",
        table_name="telegram_message_versions",
    )
    op.drop_table("telegram_message_versions")
    op.drop_index(
        "ix_telegram_messages_chat_thread_created",
        table_name="telegram_messages",
    )
    op.drop_index("ix_telegram_messages_chat_id", table_name="telegram_messages")
    op.drop_table("telegram_messages")
