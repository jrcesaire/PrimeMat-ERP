# Postes relais

Un poste relais fait tourner l'ERP dans une succursale. Les PC et mobiles du
réseau local s'y connectent ; il continue de travailler sans internet et
échange avec le serveur dès que la connexion revient.

## Ce que fait le pilote

| Sans internet | Possible |
| --- | --- |
| Consulter clients, produits, prix, devis | oui |
| Créer et modifier clients, contacts, chantiers | oui |
| Créer et modifier un devis en brouillon, l'imprimer | oui |
| Confirmer, annuler, supprimer, facturer, encaisser, livrer | non, dans l'ERP en ligne |

Le superadministrateur et les comptes des autres succursales ne se connectent
pas sur un relais : leur mot de passe n'y est pas copié.

## Installer un poste

1. Même version de l'ERP que le serveur, avec sa propre base vide (PostgreSQL
   conseillé) et sa propre `SECRET_KEY`.
2. Variables : `RELAY_MODE=true`, puis `alembic upgrade head`.
3. **Un seul processus** du backend (`uvicorn` avec un seul worker) : il porte
   la tâche d'échange.
4. Sur le serveur : Paramètres › Postes relais › Ajouter un poste. Noter le code
   (une seule utilisation, une heure).
5. Sur le poste : ouvrir l'ERP, saisir l'adresse du serveur et le code.
   L'adresse doit être en `https://` (sauf essai sur la même machine).

## Échanges

- Les saisies du poste partent aussitôt ; le serveur est relu toutes les
  `sync_minutes` minutes (Paramètres › Postes relais).
- Une fiche modifiée des deux côtés : la version du serveur est gardée, la saisie
  du poste est conservée dans « Saisies à vérifier ».
- Une fiche refusée reste sur le poste, avec le motif, dans le menu d'état.
- Versions différentes : l'échange s'arrête et le poste demande sa mise à jour.
  Mettre à jour le serveur, puis les postes.
- Poste perdu ou volé : le révoquer. Il ne peut plus rien recevoir ni envoyer.
