# Dossier de cadrage — Multi-tenant simplifié par établissement

**Produit** : GEA ERP / ERP Matériaux de construction
**Périmètre analysé** : couche d'isolation supplémentaire « établissement » (succursale)
pilotée par un administrateur, au-dessus de l'isolation « entreprise » déjà en place.
**Version** : 1.0 — statut : **à valider avant développement des phases 3+**
**Date** : 2026-12-02

## Objectif du dossier

Transformer la demande « un superadmin choisit l'établissement auquel il se
connecte ; chaque établissement a des données isolées ; tiers/catalogue restent
partagés mais éditables sans impact sur les autres » en spécifications
exploitables : règles métier, modèle de données, contrats d'API, plan
d'implémentation par phases et critères de recette.

## Situation de départ (factuelle, vérifiée dans le code)

| Élément existant | Emplacement | Conséquence |
|---|---|---|
| Isolation par `companies` | `app/core/database.py` — `TenantMixin.company_id` + listener `do_orm_execute` | déjà opérationnelle, `superadmin` = contexte `None` |
| Modèle `Agency` (agence) | `app/core/models/company.py` | existe mais **aucune table métier ne la référence** |
| `User.agency_id` | `app/core/models/user.py` | colonne présente, jamais utilisée pour filtrer |
| `Company.establishment` | `app/core/models/company.py` | champ texte libre, purement cosmétique |
| Login | `app/core/api/auth.py` | `company_code` optionnel, aucun choix d'établissement |
| Permissions `agency:*` | `app/core/services/seed_service.py` | déjà déclarées dans le seed RBAC |

Conclusion : le concept d'établissement existe **à l'état de squelette**. Le
travail consiste à le promouvoir en axe d'isolation réel, pas à partir de zéro.

## Référentiels

| Fichier | Contenu |
|---|---|
| [01-PRD.md](01-PRD.md) | Besoins, acteurs, règles métier, critères d'acceptation |
| [02-TRD.md](02-TRD.md) | Architecture, stratégie d'isolation, sécurité, alternatives écartées |
| [03-AFD.md](03-AFD.md) | Écrans, parcours, matrice de droits |
| [04-DBD.md](04-DBD.md) | Tables, colonnes, contraintes, matrice d'isolation, backfill |
| [05-BSD.md](05-BSD.md) | Endpoints, services, contrat JWT, erreurs |
| [06-IPD.md](06-IPD.md) | Phases, tâches, fichiers touchés, définitions de « terminé » |
| [07-TRACEABILITY.md](07-TRACEABILITY.md) | Besoin → règle → test |
| [08-DECISIONS-AND-OPEN-QUESTIONS.md](08-DECISIONS-AND-OPEN-QUESTIONS.md) | Arbitrages ouverts, impacts |

## Ordre de lecture

1. `01-PRD.md` pour le quoi/pourquoi.
2. `08-DECISIONS…` pour savoir ce qui reste à trancher (les décisions D-01,
   D-02 et D-05 conditionnent la suite).
3. `02-TRD.md` + `04-DBD.md` avant toute écriture de code.
4. `06-IPD.md` pour l'exécution.

## Vocabulaire (stable dans tout le dossier)

- **Entreprise** (`companies`) : personne morale cliente de l'ERP. Axe
  d'isolation **existant** (tenant de niveau 1).
- **Établissement** = **agence** (`agencies`) : succursale / magasin / site
  d'exploitation d'une entreprise. Nouvel axe d'isolation (tenant de niveau 2).
- **Socle hérité** : données rattachées à l'entreprise (`agency_id IS NULL`),
  visibles par tous ses établissements, éditables par surcharge locale.
- **Superadmin** : `users.is_superuser = True`, contourne tous les filtres.
- **Admin groupe** : `users.can_admin_all_agencies = True` (nouveau), administre
  tous les établissements sans contourner l'isolation de données.
