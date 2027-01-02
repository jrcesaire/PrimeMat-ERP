"""Postes relais : l'ERP d'une succursale qui continue sans internet.

Deux jeux de tables dans un même schéma, car le poste relais est le même ERP :

- côté **serveur** : ``relays`` (postes déclarés) et ``relay_conflicts``
  (saisies du relais écartées au profit du serveur) ;
- côté **relais** : ``relay_links`` (serveur de rattachement, une seule ligne),
  ``relay_rows`` (ce qui a été reçu), ``relay_outbox`` (ce qui reste à envoyer),
  ``relay_counters`` (identifiants déjà donnés)
  et ``relay_balances`` (ce que les clients doivent dans les autres succursales).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class Relay(Base, TenantMixin):
    """Poste relais déclaré sur le serveur, rattaché à une succursale."""

    __tablename__ = "relays"
    __agency_socle__ = True

    agency_id: Mapped[int] = MappedColumn(
        ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = MappedColumn(String(80), nullable=False)
    #: Rang du poste : il fixe la plage d'identifiants des fiches qu'il crée.
    #: Un rang n'est jamais réattribué.
    slot: Mapped[int] = MappedColumn(Integer, nullable=False, unique=True)

    #: Empreintes seulement : ni le jeton ni le code ne sont relisibles.
    token_hash: Mapped[str | None] = MappedColumn(String(64), index=True)
    pairing_hash: Mapped[str | None] = MappedColumn(String(64), index=True)
    pairing_expires_at: Mapped[datetime | None] = MappedColumn(default=None)

    paired_at: Mapped[datetime | None] = MappedColumn(default=None)
    last_seen_at: Mapped[datetime | None] = MappedColumn(default=None)
    last_sync_at: Mapped[datetime | None] = MappedColumn(default=None)
    #: Éléments en attente d'envoi, d'après le dernier contact du poste.
    pending_count: Mapped[int] = MappedColumn(Integer, default=0, nullable=False)
    #: Faux si le poste fait tourner une autre version que le serveur.
    same_version: Mapped[bool] = MappedColumn(default=True, nullable=False)
    revoked_at: Mapped[datetime | None] = MappedColumn(default=None)


class RelayConflict(Base, TenantMixin):
    """Modification faite sur un relais, écartée car le serveur avait changé."""

    __agency_socle__ = True

    relay_id: Mapped[int] = MappedColumn(
        ForeignKey("relays.id", ondelete="CASCADE"), nullable=False, index=True
    )
    table_name: Mapped[str] = MappedColumn(String(60), nullable=False)
    record_id: Mapped[int] = MappedColumn(Integer, nullable=False)
    label: Mapped[str] = MappedColumn(String(250), nullable=False)
    reason: Mapped[str] = MappedColumn(String(300), nullable=False)
    #: Saisie écartée, conservée pour être reprise à la main.
    payload: Mapped[dict[str, Any]] = MappedColumn(JSON, nullable=False)
    resolved_at: Mapped[datetime | None] = MappedColumn(default=None)


class RelayLink(Base):
    """Côté relais : rattachement au serveur (une seule ligne, ``id`` = 1)."""

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=False)
    server_url: Mapped[str] = MappedColumn(String(300), nullable=False)
    token: Mapped[str] = MappedColumn(String(100), nullable=False)
    relay_id: Mapped[int] = MappedColumn(Integer, nullable=False)
    relay_name: Mapped[str] = MappedColumn(String(80), nullable=False)
    slot: Mapped[int] = MappedColumn(Integer, nullable=False)
    company_id: Mapped[int] = MappedColumn(Integer, nullable=False)
    agency_id: Mapped[int] = MappedColumn(Integer, nullable=False)
    agency_name: Mapped[str] = MappedColumn(String(200), nullable=False)
    paired_at: Mapped[datetime] = MappedColumn(default=datetime.utcnow, nullable=False)
    last_contact_at: Mapped[datetime | None] = MappedColumn(default=None)
    last_sync_at: Mapped[datetime | None] = MappedColumn(default=None)
    last_error: Mapped[str | None] = MappedColumn(Text, default=None)


class RelayRow(Base):
    """Côté relais : empreinte de chaque ligne reçue du serveur."""

    table_name: Mapped[str] = MappedColumn(String(60), primary_key=True)
    row_key: Mapped[str] = MappedColumn(String(80), primary_key=True)
    #: Vide : la ligne est à redemander au serveur.
    hash: Mapped[str] = MappedColumn(String(16), nullable=False, default="")
    #: Empreinte du contenu seul : elle dit si le serveur a changé entre-temps.
    base: Mapped[str] = MappedColumn(String(16), nullable=False, default="")
    #: Contenu du dernier envoi, tant que le serveur n'a pas répondu.
    sent: Mapped[str] = MappedColumn(String(16), nullable=False, default="")


class RelayBalance(Base):
    """Côté relais : reste dû d'un client sur les ventes inconnues du poste."""

    #: Fiche commune du client.
    partner_id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=False)
    amount: Mapped[float] = MappedColumn(Numeric(14, 2), nullable=False)


class RelayCounter(Base):
    """Côté relais : identifiants déjà réservés dans la plage du poste.

    Celui d'une pièce supprimée ne doit jamais resservir, même après un
    redémarrage : le serveur prendrait la nouvelle pièce pour l'ancienne.
    """

    table_name: Mapped[str] = MappedColumn(String(60), primary_key=True)
    reserved: Mapped[int] = MappedColumn(Integer, nullable=False)


class RelayOutbox(Base):
    """Côté relais : fiches et devis à envoyer au serveur, dans l'ordre."""

    __tablename__ = "relay_outbox"
    __table_args__ = (
        UniqueConstraint("table_name", "row_id", name="uq_relay_outbox_row"),
        # Un numéro de version ne doit jamais resservir.
        {"sqlite_autoincrement": True},
    )

    #: Renouvelé à chaque modification : sert de numéro de version à l'envoi.
    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)
    table_name: Mapped[str] = MappedColumn(String(60), nullable=False)
    row_id: Mapped[int] = MappedColumn(Integer, nullable=False)
    queued_at: Mapped[datetime] = MappedColumn(default=datetime.utcnow, nullable=False)
    #: Motif du refus du serveur ; la ligne attend alors une correction.
    error: Mapped[str | None] = MappedColumn(Text, default=None)
