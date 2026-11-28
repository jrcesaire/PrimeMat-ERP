"""Fenêtre de service WhatsApp de 24 h (lot L3)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.notifications.window import window_label, whatsapp_window_state

NOW = datetime(2026, 11, 9, 12, 0, tzinfo=timezone.utc)


def test_sans_message_entrant_la_fenetre_est_inconnue() -> None:
    state = whatsapp_window_state(None, now=NOW)
    assert state.state == "unknown"
    assert state.needs_template


def test_message_il_y_a_une_heure_fenetre_ouverte() -> None:
    state = whatsapp_window_state(NOW - timedelta(hours=1), now=NOW)
    assert state.state == "open"
    assert state.is_open
    assert state.remaining_hours() == 23


def test_message_il_y_a_23_heures_fenetre_encore_ouverte() -> None:
    state = whatsapp_window_state(NOW - timedelta(hours=23), now=NOW)
    assert state.is_open
    assert state.remaining_hours() == 1


def test_message_il_y_a_25_heures_fenetre_fermee() -> None:
    state = whatsapp_window_state(NOW - timedelta(hours=25), now=NOW)
    assert state.state == "closed"
    assert state.needs_template
    assert state.remaining_hours() == 0


def test_date_naive_interprettee_comme_utc() -> None:
    naive = (NOW - timedelta(hours=2)).replace(tzinfo=None)
    state = whatsapp_window_state(naive, now=NOW)
    assert state.is_open


def test_libelles() -> None:
    open_state = whatsapp_window_state(NOW - timedelta(hours=6), now=NOW)
    assert "Fenêtre ouverte" in window_label(open_state)
    assert "18 h" in window_label(open_state)

    closed = whatsapp_window_state(NOW - timedelta(days=3), now=NOW)
    assert "Fenêtre fermée" in window_label(closed)

    unknown = whatsapp_window_state(None, now=NOW)
    assert "Aucun message entrant" in window_label(unknown)
