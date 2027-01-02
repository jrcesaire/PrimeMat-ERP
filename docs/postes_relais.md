# Postes relais

Un poste relais fait tourner l'ERP dans une succursale. Les PC et mobiles du
réseau local s'y connectent ; il continue de travailler sans internet et
échange avec le serveur dès que la connexion revient.

## Ce qui marche sans internet

| Sans internet | Possible |
| --- | --- |
| Consulter clients, produits, prix, devis, commandes, factures reçues | oui |
| Créer et modifier clients, contacts, chantiers | oui |
| Créer, modifier, confirmer, annuler un devis, l'imprimer | oui |
| Créer, modifier, confirmer une commande ; le stock est réservé | oui |
| Faire un bon de livraison, expédier, livrer ; le stock sort | oui, selon la règle de paiement |
| Entrées, sorties, transferts et inventaires | oui |
| Facturer, encaisser, caisse, retours de marchandise, suppressions | non, dans l'ERP en ligne |

Les encaissements se font encore en ligne. Pendant une coupure, une livraison
n'est donc possible que pour une vente déjà payée, ou dans la limite du plafond
de crédit du client. Ce plafond compte aussi ce que le client doit dans les autres
succursales, selon le dernier échange.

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
  du poste est conservée dans « Saisies à vérifier ». Exception : une vente
  confirmée ou une marchandise livrée sur le poste l'emporte, et c'est la version
  du serveur qui est conservée dans cette liste.
- Un devis confirmé des deux côtés donne une seule commande ; une commande livrée
  des deux côtés ne sort le stock qu'une fois, avec un avis à vérifier.
- Un inventaire transmet l'écart constaté, pas le nombre compté : les ventes faites
  ailleurs pendant la coupure ne sont pas effacées.
- Si les deux côtés ont vendu le même article, le stock peut devenir négatif. Un
  avis demande alors de compter l'article.
- Une fiche refusée reste sur le poste, avec le motif, dans le menu d'état.
- Versions différentes : l'échange s'arrête et le poste demande sa mise à jour.
  Mettre à jour le serveur, puis les postes.
- Une vente annulée sur le serveur mais déjà livrée par le poste est rétablie, avec
  un avis.
- Ne pas remettre en service une ancienne copie de la base d'un poste : ses numéros
  internes resserviraient. Installer plutôt une base vide et rattacher un nouveau
  poste.
- Poste perdu ou volé : le révoquer. Il ne peut plus rien recevoir ni envoyer.
