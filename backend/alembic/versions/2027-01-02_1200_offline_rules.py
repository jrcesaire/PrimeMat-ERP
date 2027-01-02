"""Règles du mode sans internet : code utilisateur, entrepôt par succursale.

Chaque compte existant reçoit un code de deux caractères, unique dans son
entreprise et conservé dans un registre (un code n'est jamais réattribué). Les
entrepôts existants restent communs à toutes les succursales.

Revision ID: offline_rules_20270102
Revises: company_payment_info_20270101
"""
from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from alembic import op

from app.core.services.user_code_service import candidate_codes

revision = "offline_rules_20270102"
down_revision = "company_payment_info_20270101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_codes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(2), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.UniqueConstraint("company_id", "code", name="uq_user_code_company_code"),
    )
    op.create_index("ix_user_codes_company_id", "user_codes", ["company_id"])
    op.create_index("ix_user_codes_user_id", "user_codes", ["user_id"])
    op.add_column("users", sa.Column("short_code", sa.String(2), nullable=True))

    with op.batch_alter_table("warehouses") as batch:
        batch.add_column(sa.Column("agency_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_warehouses_agency_id", "agencies", ["agency_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_index("ix_warehouses_agency_id", ["agency_id"])

    _assign_codes()


def _assign_codes() -> None:
    users = sa.table(
        "users",
        sa.column("id"), sa.column("company_id"), sa.column("first_name"),
        sa.column("last_name"), sa.column("short_code"),
    )
    codes = sa.table(
        "user_codes",
        sa.column("company_id"), sa.column("code"), sa.column("user_id"),
        sa.column("created_at", sa.DateTime()), sa.column("updated_at", sa.DateTime()),
    )
    bind = op.get_bind()
    rows = bind.execute(
        sa.select(users.c.id, users.c.company_id, users.c.first_name, users.c.last_name)
        .order_by(users.c.id)
    ).all()
    taken: dict[int, set[str]] = {}
    now = datetime.utcnow()
    for user_id, company_id, first_name, last_name in rows:
        used = taken.setdefault(company_id, set())
        code = next((c for c in candidate_codes(first_name, last_name) if c not in used), None)
        if code is None:
            continue
        used.add(code)
        bind.execute(sa.update(users).where(users.c.id == user_id).values(short_code=code))
        bind.execute(sa.insert(codes).values(
            company_id=company_id, code=code, user_id=user_id, created_at=now, updated_at=now,
        ))


def downgrade() -> None:
    with op.batch_alter_table("warehouses") as batch:
        batch.drop_index("ix_warehouses_agency_id")
        batch.drop_constraint("fk_warehouses_agency_id", type_="foreignkey")
        batch.drop_column("agency_id")
    op.drop_column("users", "short_code")
    op.drop_table("user_codes")
