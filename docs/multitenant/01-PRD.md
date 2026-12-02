# 01 — PRD : multi-établissement simplifié

Statut : **Confirmé** = demandé explicitement ; **Déduit** = conséquence
logique du code existant ; **Proposé** = recommandation à valider.

## 1. Problème

L'ERP isole aujourd'hui les données par **entreprise** uniquement. Un groupe
exploitant plusieurs succursales (Cocody, Yopougon, Bingerville…) n'a aucun
moyen d'obtenir : comptabilités séparées, trésoreries séparées, facturations
séparées, alors que la structure `Agency` existe déjà mais n'est reliée à rien.

## 2. Objectifs

| ID | Objectif | Mesure de succès |
|---|---|---|
| OB-1 | Isoler comptabilité / trésorerie / facturation par établissement | deux établissements ne voient jamais les pièces de l'autre (test automatisé) |
| OB-2 | Laisser l'administrateur choisir l'établissement à la connexion | parcours login → choix → dashboard en ≤ 2 clics |
| OB-3 | Éviter la ressaisie du socle commun | tiers, catalogue, identité groupe créés une fois |
| OB-4 | Autoriser la personnalisation locale sans contamination | éditer un tiers dans A ne change rien dans B |
| OB-5 | Ne pas dégrader l'existant | suite `pytest` + `npm test` verte, mono-établissement inchangé |

## 3. Acteurs

| Acteur | Droits | Écran après connexion |
|---|---|---|
| **Superadmin** (`is_superuser`) | tout, tous établissements, toutes entreprises | choix d'établissement |
| **Admin groupe** (`can_admin_all_agencies`) | administre tous les établissements de son entreprise, données filtrées | choix d'établissement |
| **Admin d'établissement** | administration de son seul établissement | dashboard direct |
| **Utilisateur multi-affectations** | travaille dans N établissements sans les administrer | choix d'établissement |
| **Utilisateur mono-affectation** | un seul établissement | dashboard direct, aucune notion de choix |

## 4. Règles métier

| ID | Règle | Nature |
|---|---|---|
| R-01 | Un utilisateur appartient à une entreprise et à **1..N établissements**. | Confirmé |
| R-02 | À la connexion, s'il a accès à **plusieurs** établissements, l'écran de choix s'affiche ; sinon l'établissement unique est sélectionné automatiquement. | Confirmé |
| R-03 | L'établissement actif est porté par le **jeton** (claim `agency_id`), jamais par un en-tête client modifiable. | Déduit (sécurité) |
| R-04 | Le changement d'établissement émet un **nouveau jeton** ; l'ancien reste valide jusqu'à expiration mais ne peut pas changer de portée. | Déduit |
| R-05 | Données **isolées** : comptabilité, trésorerie, facturation, avoirs, paiements, dépenses, immobilisations, déclarations de TVA. | Confirmé |
| R-06 | Données **héritées du socle** (entreprise) : tiers (clients/fournisseurs/partenaires), catalogue, informations générales de l'entreprise. | Confirmé |
| R-07 | Une donnée du socle **éditée depuis un établissement** produit une **surcharge locale** (copie) : les autres établissements conservent la version d'origine. | Confirmé |
| R-08 | Un administrateur peut créer des établissements et affecter des utilisateurs, dans la limite de ses droits. | Confirmé |
| R-09 | Le superadmin voit **toutes** les entreprises (aucun filtre d'entreprise) ; une fois un établissement choisi, ses **données** sont bornées à cet établissement comme pour tout autre utilisateur. | Déduit |
| R-10 | La numérotation des documents (factures, devis…) est **par établissement** (séquence distincte), pour satisfaire les obligations de séries continues. | Proposé (D-03) |
| R-11 | Aucune affectation ⇒ l'utilisateur historique conserve l'accès de niveau entreprise (compatibilité ascendante). | Déduit |
| R-12 | Toute création de pièce isole automatiquement l'établissement actif (estampillage serveur), sans dépendre du client. | Proposé |
| R-13 | Le droit d'administrer tous les établissements est porté par le **RBAC** : permission `agency:admin_all`, via le rôle système `group_admin` (D-02). Aucun booléen sur l'utilisateur. | Confirmé |
| R-14 | Un **auditeur groupe** (`group_auditor`) consulte tous les établissements en **lecture seule** : permission `agency:view_all`, aucun droit d'écriture (D-09). | Confirmé |
| R-15 | Tout jeton porte la claim `tv` (version) ; un jeton sans `tv` ou avec une version périmée est refusé (`401`) — les sessions antérieures au déploiement sont invalidées (D-10). | Confirmé |
| R-16 | Chaque établissement possède un **code de numérotation de 3 caractères**, unique dans l'entreprise, saisi à la création (D-03). | Confirmé |

## 5. Exigences fonctionnelles

| ID | Exigence |
|---|---|
| EF-01 | `POST /core/auth/login` indique si le choix d'établissement est requis et renvoie la liste des établissements autorisés. |
| EF-02 | `GET /core/auth/agencies` liste les établissements autorisés pour le jeton courant. |
| EF-03 | `POST /core/auth/select-agency` valide l'affectation puis réémet les jetons porteurs de `agency_id`. |
| EF-04 | `GET /core/auth/me` expose l'établissement actif, ses informations et le drapeau `requires_agency_selection`. |
| EF-05 | `GET/POST/PUT /core/agencies` : CRUD établissements réservé aux admins habilités. |
| EF-06 | `GET/POST/DELETE /core/agencies/{id}/users` : affectation des utilisateurs à un établissement. |
| EF-07 | Toute requête métier hors établissement actif renvoie `403 agency_required`. |
| EF-08 | Les listes/documents des domaines isolés ne contiennent que les lignes de l'établissement actif **plus** le socle hérité (`agency_id IS NULL`). |
| EF-09 | Changer d'établissement est possible à tout moment depuis le menu du compte. |
| EF-10 | Le frontend affiche en permanence l'établissement actif (en-tête). |
| EF-11 | Les pièces créées reçoivent l'établissement actif même si le payload l'omet. |
| EF-12 | Un utilisateur sans droit d'administration ne peut ni créer d'établissement ni modifier les affectations. |

## 6. Hors périmètre (cette itération)

- Facturation SaaS / abonnements par établissement.
- Isolation par schéma ou par base (voir TRD §3).
- Éditabilité du socle avec workflow de validation (proposée en phase 5).
- Consolidation groupe des comptabilités (rapports croisés — décision D-04).

## 7. Critères d'acceptation

| ID | Critère | Vérification |
|---|---|---|
| CA-01 | Un admin groupe voyant 3 établissements reçoit l'écran de choix après connexion. | test API + parcours |
| CA-02 | Un utilisateur mono-affectation ne reçoit jamais l'écran de choix et son jeton porte son établissement. | test API |
| CA-03 | Une facture créée dans A est invisible pour un utilisateur dont l'établissement actif est B. | test API |
| CA-04 | Les tiers et produits du socle sont visibles depuis A et B. | test API |
| CA-05 | La surcharge d'un tiers dans A laisse la version d'origine visible dans B. | phase 3 |
| CA-06 | Une requête métier sans établissement actif (choix en attente) renvoie `403`. | test API |
| CA-07 | La suite existante reste verte (aucune régression mono-établissement). | `pytest`, `npm test` |
