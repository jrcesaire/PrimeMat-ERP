"""Ordre des routes Achats — la route statique doit précéder l'identifiant."""

from app.modules.purchases.api.routes_suppliers import router


def test_suggestions_avant_supplier_id() -> None:
    paths = [getattr(route, "path", "") for route in router.routes]
    static = "/suppliers/suggestions"
    dynamic = "/suppliers/{supplier_id}"

    assert static in paths, f"route absente : {static}"
    assert dynamic in paths, f"route absente : {dynamic}"
    assert paths.index(static) < paths.index(dynamic), (
        "« suggestions » serait capturé comme supplier_id et renverrait un 422"
    )
