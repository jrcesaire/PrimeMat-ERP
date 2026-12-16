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

- `validation-metiers/*.png` : une capture par module et pour les dialogues RH ;
- `validation-metiers/rapport.json` : 104 vérifications, erreurs console et
  requêtes HTTP en échec ;
- code de sortie `0` si toutes les vérifications passent, `1` sinon.

## Couverture

- connexion et choix d'établissement ;
- tableau de bord ;
- catalogue et contacts ;
- ventes : devis, commandes, point de vente ;
- stock ;
- achats : demandes, commandes, réceptions, factures, fournisseurs ;
- livraisons ;
- facturation et paiements ;
- trésorerie et dépenses ;
- comptabilité : balance, écritures, grand livre, TVA ;
- paie : périodes/lots, bulletins, déclarations, employés ;
- rapports et paramètres ;
- cycle de vie RH : Éditer, Archiver, Supprimer avec affichage des trois
  validations Admin → Manager → SuperAdmin ;
- absence d'erreur console et de requête HTTP en échec.

## Résultat de la dernière exécution

- Environnement : `https://erp-dev.groupeentrepriseaka.com`
- Vérifications : **104/104**
- Erreurs console : **0**
- Requêtes HTTP en échec : **0**
- Captures : **34**
