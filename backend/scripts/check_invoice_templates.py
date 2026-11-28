"""Vérifie le choix du modèle de facture (réglage → gabarit → rendu)."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, ".")

# Importe l'application complète pour que tous les mappers SQLAlchemy soient
# connus (sinon les relations « Partner », « Company »… ne se résolvent pas).
import app.main  # noqa: E402,F401

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.documents.context import ContextBuilder  # noqa: E402
from app.core.documents.engine import DocumentEngine  # noqa: E402
from app.core.documents.templates import (  # noqa: E402
    DEFAULT_INVOICE_TEMPLATE,
    INVOICE_TEMPLATE_SETTING,
    invoice_template_key,
)
from app.core.services.setting_service import SettingService  # noqa: E402


async def main() -> int:
    engine = DocumentEngine()
    builder = ContextBuilder()
    failures: list[str] = []

    async with AsyncSessionLocal() as session:
        settings = SettingService(session)
        previous = await settings.get(INVOICE_TEMPLATE_SETTING, None)

        try:
            # 1. Modèle 2 sélectionné
            await settings.set(INVOICE_TEMPLATE_SETTING, "modele_2")
            context = await builder.build_invoice_context(19)
            template = context.get("invoice_template")
            html_two = engine.render_to_html(template, context)
            print("modèle 2 -> gabarit :", template)
            print("   marqueur m2 :", "m2-issuer-name" in html_two)
            print("   référence   :", context["invoice"].reference in html_two)
            if template != "invoice_modele_2.html":
                failures.append("gabarit 2 non appliqué")
            if "m2-issuer-name" not in html_two:
                failures.append("marqueur du modèle 2 absent")

            # 2. Retour au modèle 1
            await settings.set(INVOICE_TEMPLATE_SETTING, "modele_1")
            context = await builder.build_invoice_context(19)
            template = context.get("invoice_template")
            html_one = engine.render_to_html(template, context)
            print("modèle 1 -> gabarit :", template)
            print("   marqueur m1 :", "model-head" in html_one)
            if template != "invoice.html":
                failures.append("gabarit 1 non appliqué")
            if "model-head" not in html_one:
                failures.append("marqueur du modèle 1 absent")

            # 3. Le socle (identité des autres documents) suit le modèle
            from app.core.documents.templates import invoice_template_socle

            for key, expected in (
                ("modele_1", "_model_base.html"),
                ("modele_2", "_model_base_modele_2.html"),
            ):
                socle = invoice_template_socle(key)
                print(f"socle {key} ->", socle)
                if socle != expected:
                    failures.append(f"socle de {key} incorrect ({socle})")

            # 4. Valeur inconnue → repli sur le modèle par défaut
            print(
                "clé inconnue ->",
                invoice_template_key("modele_bidon"),
                f"(défaut attendu : {DEFAULT_INVOICE_TEMPLATE})",
            )
            if invoice_template_key("modele_bidon") != DEFAULT_INVOICE_TEMPLATE:
                failures.append("repli sur le modèle par défaut incorrect")
        finally:
            # On remet le réglage d'origine pour ne pas laisser la base modifiée.
            if previous is None:
                await settings.set(INVOICE_TEMPLATE_SETTING, DEFAULT_INVOICE_TEMPLATE)
            else:
                await settings.set(INVOICE_TEMPLATE_SETTING, previous)

    print("\néchecs :", failures or "aucun")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
