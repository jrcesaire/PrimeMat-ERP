"""Postes relais : tables du serveur et du poste.

Revision ID: relays_20270102
Revises: offline_rules_20270102
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "relays_20270102"
down_revision = "offline_rules_20270102"
branch_labels = None
depends_on = None


def _common() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id", sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    ]


def upgrade() -> None:
    op.create_table(
        "relays",
        *_common(),
        sa.Column(
            "agency_id", sa.Integer(),
            sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(64)),
        sa.Column("pairing_hash", sa.String(64)),
        sa.Column("pairing_expires_at", sa.DateTime()),
        sa.Column("paired_at", sa.DateTime()),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.Column("last_sync_at", sa.DateTime()),
        sa.Column("pending_count", sa.Integer(), nullable=False),
        sa.Column("same_version", sa.Boolean(), nullable=False),
        sa.Column("revoked_at", sa.DateTime()),
        sa.UniqueConstraint("slot", name="uq_relays_slot"),
    )
    for column in ("company_id", "agency_id", "token_hash", "pairing_hash"):
        op.create_index(f"ix_relays_{column}", "relays", [column])
    op.create_table(
        "relay_conflicts",
        *_common(),
        sa.Column(
            "relay_id", sa.Integer(),
            sa.ForeignKey("relays.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("table_name", sa.String(60), nullable=False),
        sa.Column("record_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(250), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("resolved_at", sa.DateTime()),
    )
    for column in ("company_id", "relay_id"):
        op.create_index(f"ix_relay_conflicts_{column}", "relay_conflicts", [column])

    op.create_table(
        "relay_links",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("server_url", sa.String(300), nullable=False),
        sa.Column("token", sa.String(100), nullable=False),
        sa.Column("relay_id", sa.Integer(), nullable=False),
        sa.Column("relay_name", sa.String(80), nullable=False),
        sa.Column("slot", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=False),
        sa.Column("agency_name", sa.String(200), nullable=False),
        sa.Column("paired_at", sa.DateTime(), nullable=False),
        sa.Column("last_contact_at", sa.DateTime()),
        sa.Column("last_sync_at", sa.DateTime()),
        sa.Column("last_error", sa.Text()),
    )
    op.create_table(
        "relay_rows",
        sa.Column("table_name", sa.String(60), primary_key=True),
        sa.Column("row_key", sa.String(80), primary_key=True),
        sa.Column("hash", sa.String(16), nullable=False),
        sa.Column("base", sa.String(16), nullable=False),
        sa.Column("sent", sa.String(16), nullable=False),
    )
    op.create_table(
        "relay_outbox",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("table_name", sa.String(60), nullable=False),
        sa.Column("row_id", sa.Integer(), nullable=False),
        sa.Column("queued_at", sa.DateTime(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.UniqueConstraint("table_name", "row_id", name="uq_relay_outbox_row"),
        sqlite_autoincrement=True,
    )


def downgrade() -> None:
    for name in ("relay_outbox", "relay_rows", "relay_links", "relay_conflicts", "relays"):
        op.drop_table(name)
