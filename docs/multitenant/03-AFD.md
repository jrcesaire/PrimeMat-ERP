# 03 — AFD : affinage fonctionnel

## 1. Écrans

### E-01 — Connexion (`/login`) — existant, à compléter

Aucune modification de structure. Le formulaire reste email / mot de passe /
code entreprise (optionnel). Après succès, aiguillage :

```
login OK
 ├─ setup requis            → /setup/company        (existant)
 ├─ requires_agency_selection → /select-agency       (nouveau)
 └─ sinon                   → /                    (existant)
```

### E-02 — Choix de l'établissement (`/select-agency`) — **nouveau**

| Zone | Contenu |
|---|---|
| En-tête | logo/monogramme, « Choisissez votre établissement », nom de l'utilisateur |
| Corps | cartes cliquables : nom, code, adresse (ville), badge « Siège », badge « Administration » si admin |
| Pied | lien « Se déconnecter » |
| États | chargement, liste vide (message + déconnexion), erreur API |

Comportements :

- affichée uniquement si `requires_agency_selection = true` ;
- accès direct avec un jeton déjà porteur d'un établissement ⇒ redirection `/` ;
- sélection ⇒ `POST /core/auth/select-agency` ⇒ nouveaux jetons ⇒ `/`.

### E-03 — Tableau de bord — existant, à compléter

- En-tête : nom de l'entreprise **puis nom de l'établissement actif** (remplace
  le champ libre `company.establishment`).
- Menu du compte : entrée **« Changer d'établissement »** visible si l'utilisateur
  a plusieurs établissements.

### E-04 — Paramètres › Établissements (`/dashboard/settings/establishments`) — **implémenté**

| Zone | Contenu |
|---|---|
| Liste | nom, code, ville, siège, actif, nb d'utilisateurs |
| Action | « Nouvel établissement » (nom, code, adresse, téléphone, logo optionnel) |
| Détail | identité (nom, logo, slogan, NCC, RCCM), utilisateurs affectés (ajout/retrait), indicateur « administrateur groupe » |
| Visibilité | superadmin + admin groupe uniquement |

### E-05 — Paramètres › Utilisateurs — existant (`UserForm`)

Ajout du champ **« Établissements »** (multi-sélection) et d'une case
**« Administre tous les établissements »** (réservée à l'admin groupe / superadmin).

## 2. Matrice de droits

| Action | Superadmin | Admin groupe | Admin établissement | Utilisateur |
|---|:--:|:--:|:--:|:--:|
| Voir le choix d'établissement | ✔ (tous) | ✔ (son entreprise) | ✖ (1 seul) | si ≥ 2 affectations |
| Changer d'établissement | ✔ | ✔ | ✖ | ✔ |
| Créer un établissement | ✔ | ✔ | ✖ | ✖ |
| Modifier un établissement | ✔ | ✔ | son établissement | ✖ |
| Affecter un utilisateur | ✔ | ✔ | son établissement | ✖ |
| Nommer un admin groupe | ✔ | ✖ | ✖ | ✖ |
| Données comptables/trésorerie/facturation | toutes | son établissement actif | son établissement | son établissement |
| Tiers & catalogue | tous | socle + surcharges | socle + surcharges | socle + surcharges |

## 3. Parcours détaillés

### P-01 — Superadmin, 3 établissements

1. `/login` → succès.
2. Réponse : `requires_agency_selection = true`, 3 établissements.
3. `/select-agency` → clic « Yopougon ».
4. `POST /core/auth/select-agency {agency_id}` → jetons avec `agency_id`.
5. `/` : l'en-tête affiche « GEA — Yopougon ».

### P-02 — Caissier mono-affectation

1. `/login` → succès, `requires_agency_selection = false`.
2. Jetons porteurs de l'établissement unique.
3. `/` directement ; aucune mention de choix.

### P-03 — Perte de droit en cours de session

1. L'admin retire l'utilisateur de l'établissement B.
2. La requête suivante revalide l'affectation en base → `403 agency_forbidden`.
3. Le frontend vide les jetons et renvoie vers `/select-agency` ou `/login`.

### P-04 — Choix interrompu

1. L'utilisateur ferme l'onglet sur `/select-agency`.
2. Le refresh token conserve `pending_agency = true` : aucune route métier
   n'est accessible tant que le choix n'est pas fait.

## 4. Cas limites

| Cas | Comportement attendu |
|---|---|
| Entreprise sans aucun établissement | login OK, aucun filtrage d'établissement (mode historique), avertissement côté admin |
| Utilisateur sans affectation, entreprise mono-établissement | l'établissement unique est proposé automatiquement (pas d'écran) |
| Deux établissements mais un seul actif | seuls les actifs sont proposés |
| Établissement désactivé pendant la session | requête suivante → `403`, retour au choix |
| Sélection d'un établissement non autorisé | `403 agency_forbidden` (pas de fuite d'existence) |
| Jeton ancien sans claim `agency_id` | comportement historique, aucune régression |

## 5. Messages (frontend)

| Situation | Message |
|---|---|
| Choix requis | « Sélectionnez l'établissement à administrer » |
| Aucun établissement | « Aucun établissement actif. Contactez votre administrateur. » |
| Accès refusé | « Vous n'êtes plus affecté à cet établissement. » |
| Échec réseau | reprise du message API, sinon « Serveur injoignable ». |
