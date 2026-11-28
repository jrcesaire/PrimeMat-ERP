"""Décision d'envoi vs repli manuel (lot L3).

C'est le cœur de la dégradation propre : tant qu'aucun canal n'est configuré,
l'ERP ne doit **jamais** bloquer l'utilisateur, il doit l'inviter à télécharger
le PDF et envoyer lui-même.
"""
from __future__ import annotations

from app.core.notifications.base import build_send_plan


def _email_plan(**overrides):
    params = dict(
        email_configured=True,
        whatsapp_configured=False,
        recipient_email="client@exemple.ci",
        recipient_phone=None,
        inbound_window_open=False,
        template_name=None,
    )
    params.update(overrides)
    return build_send_plan("email", **params)


def _whatsapp_plan(**overrides):
    params = dict(
        email_configured=False,
        whatsapp_configured=True,
        recipient_email=None,
        recipient_phone="+2250707070707",
        inbound_window_open=True,
        template_name="facture_v1",
        whatsapp_consent=True,
    )
    params.update(overrides)
    return build_send_plan("whatsapp", **params)


# --------------------------------------------------------------------------- #
# E-mail
# --------------------------------------------------------------------------- #
def test_email_non_configure_propose_le_manuel() -> None:
    plan = _email_plan(email_configured=False)
    assert plan.mode == "manual"
    assert plan.reason == "email_not_configured"
    assert "Téléchargez le PDF" in (plan.message or "")


def test_email_sans_adresse_propose_le_manuel() -> None:
    plan = _email_plan(recipient_email=None)
    assert plan.mode == "manual"
    assert plan.reason == "missing_email"


def test_email_configure_et_destinataire_present_envoie() -> None:
    plan = _email_plan()
    assert plan.can_send
    assert plan.channel == "email"


# --------------------------------------------------------------------------- #
# WhatsApp
# --------------------------------------------------------------------------- #
def test_whatsapp_non_configure_propose_le_manuel() -> None:
    plan = _whatsapp_plan(whatsapp_configured=False)
    assert plan.mode == "manual"
    assert plan.reason == "whatsapp_not_configured"


def test_whatsapp_sans_consentement_refuse_l_envoi_automatique() -> None:
    plan = _whatsapp_plan(whatsapp_consent=False)
    assert plan.mode == "manual"
    assert plan.reason == "missing_opt_in"


def test_whatsapp_sans_numero_propose_le_manuel() -> None:
    plan = _whatsapp_plan(recipient_phone=None)
    assert plan.reason == "missing_phone"


def test_whatsapp_numero_non_normalise_propose_le_manuel() -> None:
    plan = _whatsapp_plan(recipient_phone="0707070707")
    assert plan.reason == "invalid_phone"


def test_whatsapp_fenetre_ouverte_envoi_libre() -> None:
    plan = _whatsapp_plan(inbound_window_open=True)
    assert plan.can_send
    assert plan.whatsapp_mode == "free"
    assert plan.template is None


def test_whatsapp_fenetre_fermee_utilise_le_template() -> None:
    plan = _whatsapp_plan(inbound_window_open=False, template_name="facture_v1")
    assert plan.can_send
    assert plan.whatsapp_mode == "template"
    assert plan.template == "facture_v1"


def test_whatsapp_fenetre_fermee_sans_template_propose_le_manuel() -> None:
    plan = _whatsapp_plan(inbound_window_open=False, template_name=None)
    assert plan.mode == "manual"
    assert plan.reason == "template_missing"
