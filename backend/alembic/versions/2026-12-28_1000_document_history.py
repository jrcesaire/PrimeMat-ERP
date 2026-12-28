"""Historique des documents — nom de l'auteur figé et accès par document.

Revision ID: document_history_20261228
Revises: ai_assistant_20261226
Create Date: 2026-12-28 10:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "document_history_20261228"
down_revision = "ai_assistant_20261226"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audit_logs", sa.Column("user_name", sa.String(length=200), nullable=True))
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_column("audit_logs", "user_name")
