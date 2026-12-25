"""Lien public des devis et demandes de devis reçues du site.

Revision ID: quote_share_web_20261225
Revises: dunning_audit_20261224
Create Date: 2026-12-25 10:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "quote_share_web_20261225"
down_revision = "dunning_audit_20261224"
branch_labels = None
depends_on = None


def _common() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id", sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    ]


def upgrade() -> None:
    op.create_table(
        "quote_share_links",
        *_common(),
        sa.Column(
            "quote_id", sa.Integer(),
            sa.ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, unique=True,
        ),
        sa.Column("token", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("viewed_at", sa.DateTime()),
        sa.Column("accepted_at", sa.DateTime()),
        sa.Column("accepted_name", sa.String(200)),
        sa.Column("accepted_ip", sa.String(64)),
        sa.Column("accepted_version", sa.String(64)),
        sa.Column("blocked_reason", sa.String(500)),
    )
    op.create_table(
        "web_requests",
        *_common(),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(50), nullable=False),
        sa.Column("email", sa.String(200)),
        sa.Column("city", sa.String(120)),
        sa.Column("locality", sa.String(200)),
        sa.Column("customer_type", sa.String(20)),
        sa.Column("company_name", sa.String(200)),
        sa.Column("response_channel", sa.String(20)),
        sa.Column("delivery_requested", sa.Boolean(), nullable=False),
        sa.Column("delivery_location", sa.String(300)),
        sa.Column("notes", sa.String(2000)),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column(
            "quote_id", sa.Integer(),
            sa.ForeignKey("quotes.id", ondelete="SET NULL"), index=True,
        ),
        sa.UniqueConstraint("company_id", "reference", name="uq_web_request_reference"),
    )


def downgrade() -> None:
    op.drop_table("web_requests")
    op.drop_table("quote_share_links")
