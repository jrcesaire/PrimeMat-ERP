# Validation visuelle des processus métier

`scripts/validation-metiers.mjs` pilote un vrai Chrome via le **Chrome DevTools
Protocol (CDP)** et vérifie l'application de bout en bout, sans mock.

## Prérequis

- Node.js 22+ (WebSocket natif) ;
- Google Chrome installé (`CHROME_PATH` permet de surcharger le chemin) ;
- un compte de démonstration disposant des permissions d'administration ;
- l'URL de l'environnement cible.

## Exécution

```powershell
$env:E2E_BASE = "https://erp-dev.groupeentrepriseaka.com"
$env:E2E_EMAIL = "admin@groupeentrepriseaka.com"
$env:E2E_PASSWORD = "<mot de passe>"
node scripts/validation-metiers.mjs
```

Sorties :

- `validation-metiers/*.png` : une capture par écran métier et pour les
  dialogues RH ;
- `validation-metiers/rapport.json` : 304 vérifications, erreurs console et
  requêtes HTTP en échec ;
- code de sortie `0` si toutes les vérifications passent, `1` sinon.

## Couverture

- connexion et choix d'établissement ;
- tableau de bord ;
- catalogue : liste, création, scan ;
- contacts : liste, clients, fournisseurs, création ;
- ventes : devis, création de devis, commandes, point de vente et ses
  sous-écrans (vente, achats, réglages) ;
- stock ;
- achats : besoins, suggestions, demandes, commandes, réceptions, factures,
  fournisseurs ;
- livraisons : liste, création ;
- facturation : liste, création, relances ;
- paiements : liste, création ;
- trésorerie et dépenses : listes, création de dépense ;
- comptabilité : balance, écritures, grand livre, TVA, balance âgée,
  lettrages, audit, flux de trésorerie, avoirs, régime fiscal, exercice,
  immobilisations, résultat, grand livre tiers, échéancier, bilan ;
- paie : périodes/lots, bulletins, déclarations, déclarations annuelles,
  paramètres, employés ;
- rapports ;
- paramètres : général, établissements, utilisateurs, séquences, catégories,
  communications, documents, modules, comptabilité et assistant comptable ;
- cycle de vie RH : Éditer, Archiver, Supprimer avec affichage des trois
  validations Admin → Manager → SuperAdmin ;
- absence d'erreur console et de requête HTTP en échec.

## Résultat de la dernière exécution locale

- Environnement : `http://localhost:3000`
- Vérifications : **304/304**
- Erreurs console : **0**
- Requêtes HTTP en échec : **0**
- Captures : **76**

La validation locale a révélé puis fait corriger un 422 sur
`/purchases/suppliers/suggestions` (route statique masquée par
`/suppliers/{supplier_id}`).

## Résultat de la dernière exécution dev

- Environnement : `https://erp-dev.groupeentrepriseaka.com`
- Vérifications : **302/302**
- Erreurs console : **0**
- Requêtes HTTP en échec : **0**
- Captures : **76**
