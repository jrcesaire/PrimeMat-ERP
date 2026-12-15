# P-08 — Intégration de la conformité paie ivoirienne

**Projet :** PrimeMAT ERP  
**Objet :** recherche des règles ivoiriennes, analyse d'écart et méthode d'intégration de la CMU, du FDFP, de l'État 301 et de la DISA/DASC dans le module Paie.  
**Date :** 15/12/2026  
**Statut :** recherche validée — P-08.1 à P-08.5 livrés ; P-08.6 (validation experte) en cours.
**Périmètre :** salariés du secteur privé ivoirien, paie mensuelle, personnel local et expatrié, entreprises de droit ivoirien.  
**Hors périmètre :** droit du travail (congés, préavis, licenciement), conventions collectives, plan de formation FDFP, paie publique, télédéclaration via API.

> **Avertissement.** Ce document est une synthèse de sources publiques, dont plusieurs sources secondaires. Les taux, plafonds et échéances doivent être validés par un expert paie/comptable et, au besoin, confirmés auprès de la DGI, de la CNPS, de la CNAM et du FDFP avant mise en production. La réglementation change chaque année par loi de finances, décret ou communiqué.

---

## 0. Synthèse exécutive

### 0.1 Ce que P-08 recouvre réellement

P-08 n'est pas seulement l'ajout de quatre cases. La conformité ivoirienne impose de **séparer plusieurs assiettes** et de **distinguer quatre familles de prélèvements** :

| Famille | Qui paie | Organisme | Base | Périodicité |
|---|---|---|---|---|
| ITS | Salarié, retenu par l'employeur | DGI | Brut imposable | Mensuelle + régularisation annuelle |
| CNPS | Salarié + employeur | CNPS | Brut social, avec plafonds par branche | Mensuelle ou trimestrielle |
| CMU | Salarié + employeur | CNPS pour la CNAM | Forfait par personne couverte | Avec les cotisations CNPS |
| Taxes employeur / FDFP | Employeur seul | DGI (FDFP pour les taxes de formation) | Brut imposable | Mensuelle |
| États annuels | Employeur | DGI et CNPS | Cumuls annuels | Annuelle |

### 0.2 Les six constats majeurs

1. **Le calcul CNPS actuel est faux pour les branches autres que la retraite.** Le module applique 15,45 % à une base plafonnée à 3 375 000 FCFA. Or seules les retraites (6,3 % + 7,7 %) sont plafonnées à 3 375 000 FCFA. Les prestations familiales (5 %), la maternité (0,75 %) et les accidents du travail (2 à 5 %) sont plafonnées à **75 000 FCFA par mois**. À 800 000 FCFA de brut et avec un taux AT de 2 %, l'employeur doit 67 412,50 FCFA de CNPS, contre 123 600 FCFA avec le calcul actuel ; à 4 000 000 FCFA, 265 687,50 FCFA contre 521 437,50 FCFA.
2. **La CMU est absente.** Elle coûte 1 000 FCFA par personne couverte et par mois, répartis 50/50 entre l'employeur et le salarié. Elle ne se calcule pas sur le salaire et ne figure ni sur la DISA ni sur la DASC.
3. **Le FDFP et la contribution nationale sont absents.** Les taxes employeur représentent **2,8 % du brut imposable pour le personnel local** (1,2 % contribution nationale + 0,4 % taxe d'apprentissage + 1,2 % formation continue) et **12 % pour le personnel expatrié** (9,2 % contribution employeur + 1,2 % + 0,4 % + 1,2 %). Le FDFP est déjà inclus dans ces taux : il ne faut jamais ajouter 1,6 % une seconde fois.
4. **Le module ne distingue pas le brut payé, le brut imposable et le brut social.** Le champ `gross` agrège aujourd'hui toutes les catégories `BASE` et `PRIME`, y compris d'éventuels éléments non imposables. L'ITS et les taxes employeur doivent être calculés sur le **brut imposable**, la CNPS sur le **brut social**, et la CMU sur un **nombre de personnes**.
5. **Les déclarations sont partielles.** Le module produit un bordereau CNPS et un état ITS, mais pas la CMU, le FDFP, l'État 301, la DISA, la DASC, ni la régularisation annuelle de l'ITS. Il ne suit pas non plus les statuts « généré / déposé / payé ».
6. **La comptabilisation mélange les dettes.** `post_payslip` crédite aujourd'hui le même compte social pour la CNPS, les éventuelles taxes et les charges patronales. Il faut ventiler CNPS, CMU, ITS, FDFP et contribution nationale sur des comptes de tiers distincts.

### 0.3 Recommandation

Traiter P-08 en **six lots** :

| Lot | Contenu | Priorité |
|---|---|---|
| P-08.1 | Correction des assiettes et du calcul CNPS ; ajout CMU | **P0 — bloquant** |
| P-08.2 | Taxes employeur, FDFP, contribution nationale, comptabilisation | **P0** |
| P-08.3 | Déclarations mensuelles DGI / CNPS / CMU / FDFP | **P1** |
| P-08.4 | Déclarations annuelles : régularisation ITS, État 301, DISA, DASC | **P1** |
| P-08.5 | Frontend, calendrier de conformité, exports, audit | **P1** |
| P-08.6 | Tests, reprise des données, validation experte | **P0 transverse** |

Effort indicatif : **26 à 34 j/h**, hors validation métier et hors FDFP « plan de formation ».

### 0.4 Décisions à prendre avant tout développement

1. Corrige-t-on le calcul CNPS **immédiatement**, indépendamment du reste de P-08 ? *(recommandé : oui)*
2. Quel est le **taux AT/MP** notifié par la CNPS à l'entreprise ? *(2 à 5 %, selon l'activité)*
3. Gère-t-on les **expatriés** dès ce lot ? *(recommandé : oui, au moins le drapeau et les 12 %)*
4. Modélise-t-on les **ayants droit CMU** dans une table famille, ou par des compteurs sur l'employé ? *(recommandé : table famille)*
5. Quelle méthode retient-on pour la **régularisation annuelle de l'ITS** ? *(recommandé : report des cumuls + corrections, puis annualisation validée par la DGI)*
6. Intègre-t-on le **plan de formation FDFP** ou seulement les deux taxes ? *(recommandé : taxes seulement dans P-08)*
7. Applique-t-on les nouvelles règles aux **paies déjà validées** ? *(recommandé : non, sauf correction explicite et tracée)*

---

## 1. Périmètre, sources et méthode

### 1.1 Périmètre fonctionnel

**Inclus :**

- salariés mensuels, journaliers et horaires du secteur privé ;
- personnel local et expatrié ;
- calcul ITS, CNPS, CMU, contribution nationale, taxe d'apprentissage, taxe de formation continue ;
- déclarations mensuelles et annuelles DGI/CNPS ;
- comptabilisation des dettes et charges ;
- paramétrage par version de taux ;
- audits, exports PDF/Excel/CSV.

**Exclu de P-08 :**

- calcul des heures supplémentaires, congés, absences, préavis, indemnités de rupture ;
- conventions collectives et grilles salariales ;
- plan de formation FDFP, demandes de remboursement et FDFP Connect ;
- télédéclaration automatisée sur e-impôts ou e-CNPS (pas d'API publique documentée) ;
- contentieux, contrôles et redressements ;
- paie des fonctionnaires et agents de l'État ;
- conventions fiscales internationales et détachement.

### 1.2 Sources officielles utilisées

| Source | Ce qu'elle établit | Usage |
|---|---|---|
| Code général des impôts (CGI), édition 2025, art. 115 à 146 | Barème ITS, RICF, retenue, régularisation, État 301, contribution employeur, FDFP | Référence principale |
| DGI, *Le système fiscal ivoirien*, p. 34-36 | État 301, échéances, contenu, contribution employeur | Référence officielle |
| DGI, note de service n° 00026 du 03/01/2024 | Base ITS sans abattement de 20 %, base et taux de la contribution employeur | Référence officielle |
| DGI, *Impôts et taxes en Côte d'Ivoire*, édition 2025 | Taux 9,2 / 1,2 / 0,4 / 1,2 %, total 2,8 / 12 % | Référence officielle |
| DGI, *Calendrier des obligations fiscales* | État 301 au 30 mai / 30 juin | Référence officielle |
| CNPS, *Guide employeur*, 2021 | Taux, assiette, plafonds, DISA, périodicité | Référence, à corriger par le communiqué 2023 |
| CNPS, communiqué du 11/01/2023 | Plafonds 75 000 et 3 375 000 FCFA | **Prime sur le guide 2021** |
| CNPS, formulaire DISA EN-GIC-11 v04 | Contenu de la DISA, échéance 31 mars | Référence officielle |
| CNPS, formulaire DASC EN-GRC-10 v05 | Contenu et logique de la DASC | Référence officielle |
| Service public ivoirien, fiche CMU | 1 000 FCFA/personne/mois, 50/50, conjoint + 6 enfants | Référence officielle |

### 1.3 Sources secondaires de recoupement

| Source | Apport | Prudence |
|---|---|---|
| Izi Paie, *État 301, DISA et DASC*, 11/11/2026 | Détail des échéances, contenu, pénalités | Très bonne synthèse, mais non officielle |
| AfricaPaieRH, fiches 2026 | Taux, plafonds, barème, calendrier | Recoupe les textes |
| OpenAccountants, *Ivory Coast Payroll 2026* | Total 2,8 / 12 %, FDFP inclus | Recoupe la DGI |
| Weplanify / Jatè, guides ITS 2026 | Méthode ITS, parts, RICF, exemples | Recoupe le CGI |
| CAF SARL-U | FDFP 0,4 + 1,2 = 1,6 % | Recoupe le CGI |
| AIP / Yessouan, CMU 2026 | Fin de « CMU zéro cotisation », reprise janvier 2026 | Annonce ministérielle |

### 1.4 Règles de fiabilité retenues

1. **Texte officiel > source secondaire.** En cas de divergence, le CGI, le Code de prévoyance sociale, les formulaires CNPS et les communiqués DGI priment.
2. **Communiqué CNPS 2023 > guide CNPS 2021.** Le guide 2021 contient encore 70 000 FCFA et 2 700 000 FCFA, valeurs périmées depuis le SMIG 2023.
3. **Note DGI 2024 > e-book DGI ancien.** La note n° 00026 confirme la suppression de l'abattement de 20 % et la base brute de la contribution employeur.
4. **Le barème ITS 2024 est reconduit en 2025 et 2026**, sous réserve de la loi de finances suivante.
5. **Les taux FDFP sont ceux du CGI 2025** ; le site FDFP était indisponible lors de la recherche, mais les taux sont recoupés par la DGI et plusieurs sources.
6. **Les échéances 2026/2027 doivent être revérifiées** : les dates tombant un week-end ne sont pas automatiquement reportées.

### 1.5 Points restant à confirmer

| Point | Pourquoi | Recommandation |
|---|---|---|
| Formule exacte de la régularisation annuelle ITS | Le CGI impose de comparer le total annuel à l'impôt dû, sans expliciter l'annualisation | Faire valider par la DGI ou un expert paie |
| Taux AT/MP | Varie de 2 à 5 % selon l'activité, notifié par la CNPS | Récupérer la notification CNPS de l'entreprise |
| CMU après 2026 | La mesure « zéro cotisation » 2025 a pris fin ; les cotisations ont repris en 2026 | Vérifier chaque communiqué CNAM/CNPS |
| Transport exonéré hors Abidjan | Les sources divergent (24 000/20 000 ou 25 000/21 000) | Confirmer par arrêté / note DGI |
| Format de fichier DISA | e-DISA / e-CNPS, fichier Excel non protégé | Tester avec la CNPS |
| Comptes comptables des taxes | 433000, 447300/447400 ou 447800 | Valider avec l'expert-comptable |


---

## 2. Paramètres légaux de référence (2026)

> Tous les montants sont en francs CFA (XOF). Les taux sont donnés en pourcentage. La date d'effet et la source doivent être stockées avec chaque paramètre.

### 2.1 SMIG et plafonds CNPS

| Paramètre | Valeur | Depuis | Source |
|---|---:|---|---|
| SMIG mensuel | **75 000** | 01/01/2023 | Décret n° 2022-986 ; communiqué CNPS 11/01/2023 |
| Plafond retraite | **3 375 000** / mois (45 × SMIG) | 01/01/2023 | Communiqué CNPS 11/01/2023 |
| Plafond PF / maternité / AT-MP | **75 000** / mois | 01/01/2023 | Communiqué CNPS 11/01/2023 |
| Plancher de cotisation | **75 000** / mois (toutes branches) | 01/01/2023 | Communiqué CNPS 11/01/2023 |

**Conséquence :** la base retraite et la base des autres branches sont **différentes**. Un seul plafond de 3 375 000 FCFA pour toutes les branches est une erreur.

### 2.2 ITS — barème mensuel

L'ITS s'applique au **brut imposable mensuel**, sans abattement de 20 % et sans déduction des cotisations salariales (CGI art. 119 ; note DGI n° 00026).

| Tranche de revenu mensuel | Taux | Impôt cumulé au haut de la tranche |
|---|---:|---:|
| 0 – 75 000 | 0 % | 0 |
| 75 001 – 240 000 | 16 % | 26 400 |
| 240 001 – 800 000 | 21 % | 144 000 |
| 800 001 – 2 400 000 | 24 % | 528 000 |
| 2 400 001 – 8 000 000 | 28 % | 2 096 000 |
| Au-delà de 8 000 000 | 32 % | — |

**Formule :** `ITS_BRUT = Σ taux_i × portion_de_base_dans_la_tranche_i`.

### 2.3 RICF — réduction pour charges de famille

| Nombre de parts | Réduction mensuelle | Réduction annuelle |
|---:|---:|---:|
| 1 | 0 | 0 |
| 1,5 | 5 500 | 66 000 |
| 2 | 11 000 | 132 000 |
| 2,5 | 16 500 | 198 000 |
| 3 | 22 000 | 264 000 |
| 3,5 | 27 500 | 330 000 |
| 4 | 33 000 | 396 000 |
| 4,5 | 38 500 | 462 000 |
| 5 | 44 000 | 528 000 |

**Règles de parts (CGI art. 120) :**

- célibataire, divorcé ou veuf sans enfant : **1 part** ;
- marié sans enfant : **2 parts** ;
- célibataire ou divorcé avec enfant(s) : **1,5 part + 0,5 par enfant** ;
- marié ou veuf avec enfant(s) : **2 parts + 0,5 par enfant** ;
- enfant handicapé, mineur ou majeur : **+1 part** au lieu de +0,5 ;
- plafond : **5 parts** ;
- situation retenue : **1er janvier** de l'année, sauf mariage ou augmentation des charges en cours d'année, où l'on retient le **31 décembre** ;
- à défaut de déclaration, l'employeur applique **1 part** (enfant mineur non chef de famille).

**ITS net :** `ITS_NET = max(0, ITS_BRUT − RICF)`. La RICF ne peut pas rendre l'ITS négatif.

### 2.4 CNPS — taux, parts et plafonds

| Branche | Taux salarié | Taux employeur | Total | Plafond mensuel |
|---|---:|---:|---:|---:|
| Retraite (vieillesse, invalidité, décès) | **6,30 %** | **7,70 %** | 14,00 % | **3 375 000** |
| Prestations familiales | — | **5,00 %** | 5,00 % | **75 000** |
| Assurance maternité | — | **0,75 %** | 0,75 % | **75 000** |
| Accidents du travail / maladies professionnelles | — | **2,00 à 5,00 %** | 2,00 à 5,00 % | **75 000** |

**Total employeur CNPS :** `7,70 + 5,00 + 0,75 + taux_AT` = **15,45 % à 18,45 %**, avec des plafonds distincts. Le taux AT est **notifié par la CNPS** selon l'activité ; il ne se choisit pas.

**Assiette CNPS (Code de prévoyance sociale, art. 23) :**

- ensemble des salaires, **y compris avantages en nature** et indemnités diverses ;
- à l'exclusion des indemnités ayant le caractère de **remboursement de frais** ;
- déductions limitées pour panier, salissure, tenue, outillage et transport, dans les limites légales ;
- base minimale : **SMIG** ;
- plafonds mensuels ci-dessus, à multiplier par 3 pour un trimestre ; le traitement des périodes incomplètes (entrée/sortie) est à confirmer auprès de la CNPS.

**Ne pas confondre :** les prestations familiales (5 %) et la maternité (0,75 %) sont deux lignes distinctes dans la DASC, même si la DISA les regroupe dans une seule colonne de salaires.


### 2.5 CMU — couverture maladie universelle

| Élément | Règle |
|---|---|
| Cotisation | **1 000 FCFA par personne couverte et par mois** |
| Répartition | **50 % employeur / 50 % salarié**, soit 500 / 500 |
| Personnes couvertes par l'employeur | le salarié, son conjoint, et **6 enfants maximum de moins de 21 ans** |
| Au-delà de 6 enfants | la totalité de la cotisation des enfants supplémentaires est à la charge du salarié (1 000 FCFA/personne) |
| Organisme de prélèvement | CNPS, pour le compte de la CNAM |
| Base | **forfait par personne**, jamais un pourcentage du salaire |
| DISA / DASC | **la CMU n'y figure pas** ; elle doit être déclarée à part |
| Enrôlement | gratuit ; droits ouverts après un mois de cotisation |
| Obligation | toute personne résidant en Côte d'Ivoire depuis le 01/07/2019 |

**Historique 2025 :** la mesure « CMU zéro cotisation » a couvert la période du **1er mai au 31 décembre 2025** pour les primo-assurés. Les cotisations ont **repris en janvier 2026**. Le module doit donc pouvoir porter un paramètre `cmu_exempt` par période, mais l'année 2026 se calcule normalement.

**Formules :**

```text
CMU_EMPLOYEUR = 500 × (1 + CONJOINT_COUVERT + min(ENFANTS_MOINS_21, 6))
CMU_SALARIE   = 500 × (1 + CONJOINT_COUVERT + min(ENFANTS_MOINS_21, 6))
                + 1 000 × max(0, ENFANTS_MOINS_21 - 6)
CMU_TOTAL     = 1 000 × (1 + CONJOINT_COUVERT + ENFANTS_MOINS_21)
```

Si le conjoint n'est pas couvert ou si l'entreprise ne prend en charge que le salarié, `CONJOINT_COUVERT = 0`. Le nombre d'enfants doit être calculé à partir de leurs dates de naissance, pas saisi comme un simple compteur.

### 2.6 Taxes employeur et FDFP

| Taxe | Personnel local | Personnel expatrié | Bénéficiaire | Base |
|---|---:|---:|---|---|
| Contribution employeur proprement dite | **0 %** (exonérée) | **9,20 %** | Budget de l'État | Brut imposable |
| Contribution nationale (CN) | **1,20 %** | **1,20 %** | Budget de l'État | Brut imposable |
| Taxe d'apprentissage (FDFP) | **0,40 %** | **0,40 %** | FDFP | Brut imposable |
| Taxe additionnelle formation continue (FDFP) | **1,20 %** | **1,20 %** | FDFP | Brut imposable |
| **Total** | **2,80 %** | **12,00 %** | | |

**Points clés :**

- le total de **2,8 % local / 12 % expatrié inclut déjà le FDFP** (1,6 %) : ne jamais ajouter 1,6 % en plus ;
- les taxes sont **à la charge exclusive de l'employeur** et ne se retiennent pas sur le salaire ;
- l'assiette est le **brut imposable**, sans abattement de 20 % (note DGI n° 00026) ;
- la contribution employeur proprement dite est **exonérée pour le personnel local** ; seules la CN, la taxe d'apprentissage et la taxe de formation restent dues ;
- pour l'expatrié, la CE proprement dite est de **9,2 %**, puis 1,2 + 0,4 + 1,2 = **12 % au total** ;
- les taxes FDFP sont déclarées et payées **mensuellement avec la contribution employeur** ; le plan de formation et les remboursements FDFP relèvent d'un autre processus ;
- les anciens textes (décret n° 92-529) mentionnent 0,5 % et 1,5 % ; le CGI 2025 et la DGI retiennent **0,4 % et 1,2 %**. Ce sont ces derniers taux qui s'appliquent.

### 2.7 Exonérations et seuils utiles

| Dispositif | Effet | Durée / limite | Source |
|---|---|---|---|
| Premier emploi | Exonération de **contribution nationale** | 2 ans à compter de l'embauche | CGI art. 136 |
| Personnel local — embauche hors premier emploi | Exonération de **contribution nationale** | 1 an (disposition à confirmer avec la DGI) | CGI art. 136 |
| Personnel handicapé | Exonération **CN + taxe apprentissage + taxe formation** | 5 ans à compter de l'embauche | CGI art. 136 |
| Stagiaire en stage d'embauche | Exonération de **contribution nationale** | 12 mois, indemnité ≤ 150 000 FCFA/mois | CGI art. 136 bis |
| État 301 | Déclaration par salarié si rémunération annuelle **> 235 000 FCFA** | Seuil inapplicable aux fonctions multi-employeurs | CGI art. 128 |
| Pensions / rentes | Déclaration si > 20 000 FCFA | Annuel | CGI art. 129 |
| Transport | Exonération dans la limite du barème | 30 000 FCFA Abidjan (à confirmer hors Abidjan) | Arrêté / note DGI |
| Apprenti | Base CNPS = 50 % du SMIG (contrat d'apprentissage) | Selon contrat | Guide CNPS |

**Attention :** l'exonération « premier emploi » ne vise que la **contribution nationale** ; elle ne supprime ni la taxe d'apprentissage, ni la taxe de formation, ni la CNPS. L'exonération « handicapé » vise bien les trois taxes.

### 2.8 Carte de paramètres à stocker

```yaml
smig: 75000
cnps:
  retirement_employee_rate: 6.30
  retirement_employer_rate: 7.70
  family_allowance_rate: 5.00
  maternity_rate: 0.75
  at_rate: 2.00          # à remplacer par le taux notifié CNPS
  retirement_ceiling: 3375000
  other_branches_ceiling: 75000
  floor: 75000
cmu:
  rate_per_person: 1000
  employer_share: 500
  employee_share: 500
  max_children_covered: 6
its:
  brackets:
    - {up_to: 75000, rate: 0}
    - {up_to: 240000, rate: 16}
    - {up_to: 800000, rate: 21}
    - {up_to: 2400000, rate: 24}
    - {up_to: 8000000, rate: 28}
    - {up_to: null, rate: 32}
  ricf_per_half_part: 5500
  max_parts: 5
employer_taxes:
  contribution_nationale: 1.20
  taxe_apprentissage: 0.40
  taxe_formation: 1.20
  ce_expatriee: 9.20
```


---

## 3. Règles de calcul et méthode d'intégration

### 3.1 Trois assiettes à séparer

Le module actuel ne connaît qu'un `gross`. Il faut introduire trois notions distinctes :

| Assiette | Contenu | Sert à |
|---|---|---|
| `BRUT_PAYE` | Tous les gains versés : base, primes, indemnités, avantages, transport non imposable | Net à payer, coût employeur, comptabilité |
| `BRUT_IMPOSABLE` | Gains imposables + avantages en nature + part imposable du transport | ITS, contribution nationale, FDFP |
| `BRUT_SOCIAL` | Salaires et avantages en nature, hors remboursements de frais et allocations exonérées dans les limites CNPS | CNPS |

**Règle d'or :** une ligne de paie doit porter des **drapeaux** `is_taxable`, `is_social`, `is_cmu`, `is_employer_tax`, plutôt qu'un simple code de catégorie. Cela évite les formules fragiles et permet de traiter les exonérations.

### 3.2 Ordre de calcul recommandé

1. Calculer les gains (`BASE`, `PRIME`, `GAIN`) et les éléments non imposables.
2. Calculer `BRUT_PAYE`, `BRUT_IMPOSABLE`, `BRUT_SOCIAL`.
3. Calculer les bases plafonnées CNPS :
   - `BASE_RETRAITE = min(max(BRUT_SOCIAL, SMIG), 3 375 000)` ;
   - `BASE_AUTRES = min(max(BRUT_SOCIAL, SMIG), 75 000)`.
4. Calculer la CNPS salarié (retraite uniquement).
5. Calculer la CMU salarié (forfait).
6. Calculer l'ITS brut sur `BRUT_IMPOSABLE`, puis la RICF, puis l'ITS net.
7. Calculer la CNPS employeur (retraite, PF, maternité, AT).
8. Calculer la CMU employeur.
9. Calculer la contribution nationale, la taxe d'apprentissage et la taxe de formation.
10. Calculer la CE expatrié si applicable.
11. Calculer le net à payer et le coût employeur.
12. Comptabiliser par nature de dette.

### 3.3 Formules de référence

```text
# Bases
BRUT_PAYE      = somme(gains versés)
BRUT_IMPOSABLE = somme(gains imposables + avantages en nature + transport imposable)
BRUT_SOCIAL    = somme(gains soumis à CNPS)
BASE_RETRAITE  = min(max(BRUT_SOCIAL, SMIG), 3_375_000)
BASE_AUTRES    = min(max(BRUT_SOCIAL, SMIG), 75_000)

# Salarié
CNPS_RET_SAL   = BASE_RETRAITE × 6,30 %
CMU_SAL        = 500 × (1 + CONJOINT + min(ENFANTS, 6))
                 + 1_000 × max(0, ENFANTS - 6)
ITS_BRUT       = barème_progressif(BRUT_IMPOSABLE)
RICF           = min(ITS_BRUT, max(0, PARTS - 1) × 2 × RICF_HALF)
ITS_NET        = max(0, ITS_BRUT - RICF)

# Employeur — CNPS
CNPS_RET_PAT   = BASE_RETRAITE × 7,70 %
CNPS_PF_PAT    = BASE_AUTRES × 5,00 %
CNPS_MAT_PAT   = BASE_AUTRES × 0,75 %
CNPS_AT_PAT    = BASE_AUTRES × taux_AT
CNPS_PAT_TOTAL = CNPS_RET_PAT + CNPS_PF_PAT + CNPS_MAT_PAT + CNPS_AT_PAT

# Employeur — CMU
CMU_PAT        = 500 × (1 + CONJOINT + min(ENFANTS, 6))

# Employeur — taxes
CN_PAT         = BRUT_IMPOSABLE × 1,20 %
TAP_PAT        = BRUT_IMPOSABLE × 0,40 %
TFP_PAT        = BRUT_IMPOSABLE × 1,20 %
CE_EXPAT_PAT   = BRUT_IMPOSABLE × 9,20 %   # expatriés uniquement
TAXES_PAT      = CN_PAT + TAP_PAT + TFP_PAT + CE_EXPAT_PAT

# Net et coût
NET_A_PAYER    = BRUT_PAYE - CNPS_RET_SAL - CMU_SAL - ITS_NET - autres retenues
COUT_EMPLOYEUR = BRUT_PAYE + CNPS_PAT_TOTAL + CMU_PAT + TAXES_PAT
```

**Arrondis :** calculer en `Decimal`, arrondir au franc à la fin de chaque ligne, puis sommer. Ne pas arrondir les taux ni les bases intermédiaires.


### 3.4 Exemples chiffrés

#### Cas A — salarié local, 800 000 FCFA, 3 parts, conjoint + 2 enfants

| Élément | Calcul | Montant |
|---|---|---:|
| Brut imposable | — | 800 000 |
| ITS brut | 165 000 × 16 % + 560 000 × 21 % | 144 000 |
| RICF | 4 demi-parts supplémentaires × 5 500 | −22 000 |
| **ITS net** | | **122 000** |
| CNPS retraite salarié | 800 000 × 6,3 % | 50 400 |
| CMU salarié | 4 personnes × 500 | 2 000 |
| **Net à payer** | 800 000 − 50 400 − 2 000 − 122 000 | **625 600** |
| CNPS retraite employeur | 800 000 × 7,7 % | 61 600 |
| CNPS PF | 75 000 × 5 % | 3 750 |
| CNPS maternité | 75 000 × 0,75 % | 562,50 |
| CNPS AT (2 %) | 75 000 × 2 % | 1 500 |
| CMU employeur | 4 × 500 | 2 000 |
| Contribution nationale | 800 000 × 1,2 % | 9 600 |
| Taxe apprentissage | 800 000 × 0,4 % | 3 200 |
| Taxe formation | 800 000 × 1,2 % | 9 600 |
| **Coût employeur** | 800 000 + 67 412,50 + 2 000 + 22 400 | **891 812,50** |

> Nota : le net ci-dessus suppose que les 800 000 FCFA sont entièrement imposables et qu'il n'y a ni transport exonéré, ni avance, ni autre retenue.

#### Cas B — salarié local, 4 000 000 FCFA, 2 parts

| Élément | Montant |
|---|---:|
| ITS brut | 976 000 |
| RICF | −11 000 |
| **ITS net** | **965 000** |
| CNPS retraite salarié | 212 625 |
| CNPS retraite employeur | 259 875 |
| CNPS PF + maternité + AT (2 %) | 5 812,50 |
| **CNPS employeur total** | **265 687,50** |
| Taxes employeur 2,8 % | 112 000 |

L'ancien calcul (15,45 % sur 3 375 000) donnerait **521 437,50 FCFA** de CNPS employeur, soit **255 750 FCFA de trop**.

#### Cas C — salarié expatrié, 800 000 FCFA

| Taxe | Taux | Montant |
|---|---:|---:|
| CE proprement dite | 9,20 % | 73 600 |
| Contribution nationale | 1,20 % | 9 600 |
| Taxe apprentissage | 0,40 % | 3 200 |
| Taxe formation | 1,20 % | 9 600 |
| **Total** | **12,00 %** | **96 000** |

#### Cas D — salarié au SMIG, 60 000 FCFA

- ITS : **0** (tranche à 0 %).
- CNPS : la base est portée au **SMIG 75 000**, même si le salaire est inférieur.
- CNPS salarié : 75 000 × 6,3 % = **4 725**.
- CNPS employeur retraite : 75 000 × 7,7 % = **5 775**.
- PF + maternité + AT (2 %) : 5 812,50.
- CMU : 1 000 FCFA pour le salarié seul, 500/500.

### 3.5 Cas particuliers à traiter

| Cas | Règle | Impact |
|---|---|---|
| Premier emploi | CN exonérée 2 ans ; FDFP et CNPS dus | Flag `first_job_date` |
| Embauche locale hors premier emploi | CN exonérée 1 an (à confirmer DGI) | Flag `hire_date` + règle |
| Travailleur handicapé | CN + FDFP exonérés 5 ans | Flag `disabled_since` |
| Stagiaire | CN exonérée si ≤ 150 000/mois et ≤ 12 mois | Contrat + indemnité |
| Apprenti | Base CNPS = 50 % du SMIG | Type de contrat |
| Temps partiel | Plancher et plafonds à proratiser | À valider avec la CNPS |
| Entrée/sortie en cours de mois | prorata du salaire et des plafonds | `date_from` / `date_to` |
| Départ | régularisation ITS immédiate + liste État 301 | Événement de sortie |
| Expatrié | CE 9,2 % + CN/FDFP 2,8 % = 12 % | Flag `is_expatriate` |
| CMU 2025 | exonération du 01/05 au 31/12/2025 | Paramètre par période |
| Enfant > 21 ans | non couvert par la CMU | Date de naissance |
| Enfant handicapé | +1 part ITS, +1 personne CMU | Table famille |

### 3.6 Erreurs à ne pas reproduire

1. Appliquer 15,45 % à la base retraite pour toutes les branches.
2. Utiliser 70 000 FCFA ou 2 700 000 FCFA (valeurs 2021).
3. Calculer l'ITS après déduction de la CNPS salarié.
4. Réintroduire l'abattement de 20 % supprimé en 2024.
5. Ajouter 1,6 % de FDFP au total 2,8 %.
6. Calculer la CMU en pourcentage du salaire.
7. Inclure la CMU dans la DISA ou la DASC.
8. Appliquer la RICF sans plafonner à 5 parts.
9. Oublier le plancher CNPS au SMIG.
10. Comptabiliser toutes les dettes sur le même compte 431000.


---

## 4. Déclarations à produire

### 4.1 Déclaration mensuelle DGI — ITS et taxes employeur

**Contenu attendu :**

- ITS retenu par salarié et total ;
- contribution nationale (1,2 %) ;
- taxe d'apprentissage (0,4 %) ;
- taxe de formation continue (1,2 %) ;
- CE proprement dite pour les expatriés (9,2 %) ;
- base brute imposable par salarié ;
- rappel des périodes et du régime fiscal.

**Échéances (CGI art. 126 et 138) :**

| Situation | Échéance |
|---|---|
| Centre des impôts | **15** du mois suivant |
| DGE / DME — industriel, pétrolier, minier | **10** du mois suivant |
| DGE / DME — commercial | **15** du mois suivant |
| DGE / DME — prestataire de services | **20** du mois suivant |

**À ne pas confondre :** l'État 301 n'est pas la déclaration mensuelle. La déclaration mensuelle paie l'ITS et les taxes ; l'État 301 récapitule l'année.

### 4.2 Déclaration mensuelle ou trimestrielle CNPS + CMU

**Périodicité :**

- **mensuelle** si l'employeur occupe **20 salariés ou plus** ;
- **trimestrielle** si l'effectif est **inférieur à 20** ;
- dépôt et paiement dans les **15 premiers jours** qui suivent le mois ou le trimestre (guide CNPS 2021 ; vérifier l'échéance opérationnelle du portail e-CNPS).

**Contenu CNPS par branche :**

| Branche | Base | Taux salarié | Taux employeur |
|---|---|---:|---:|
| Retraite | min(brut social, 3 375 000) | 6,30 % | 7,70 % |
| Prestations familiales | min(brut social, 75 000) | — | 5,00 % |
| Assurance maternité | min(brut social, 75 000) | — | 0,75 % |
| AT/MP | min(brut social, 75 000) | — | taux notifié |

**Contenu CMU :**

- nombre de personnes couvertes ;
- part salariale (500/personne, + 1 000 au-delà de 6 enfants) ;
- part employeur (500/personne dans la limite du salarié + conjoint + 6 enfants) ;
- total.

**Point important :** la CMU ne doit pas être fondue dans les totaux DISA/DASC. Elle peut être présentée dans le même bordereau CNPS, mais sur une **section distincte**.

### 4.3 Régularisation annuelle de l'ITS — février

**Obligation :** l'employeur totalise, pour chaque salarié, les sommes imposables de l'année et les retenues effectuées, puis ajuste la dernière retenue ou rembourse le trop-perçu (CGI art. 123 et 132). La régularisation est aussi obligatoire au départ du salarié et à la fermeture de l'entreprise.

**Échéances :**

- **15 février** pour les entreprises relevant d'un centre des impôts ;
- **10, 15 ou 20 février** pour la DGE/DME, selon le secteur (industrie, commerce, services).

**Méthode recommandée pour PrimeMAT :**

1. Calculer les cumuls annuels par salarié : `BRUT_IMPOSABLE`, `ITS_BRUT`, `RICF`, `ITS_NET`, mois payés.
2. Calculer l'impôt annuel dû selon la méthode validée par la DGI. **Deux options :**
   - **Option A (prudente) :** somme des ITS mensuels recalculés ; la régularisation ne corrige que les erreurs, changements de situation familiale, départs et éléments oubliés.
   - **Option B (annualisation) :** appliquer le barème mensuel à `BRUT_IMPOSABLE_ANNUEL / 12`, multiplier par 12, appliquer la RICF annuelle, puis comparer aux retenues.
3. Écrire un ajustement signé sur le dernier bulletin de l'année (ou un bulletin de régularisation).
4. Générer un état de régularisation par salarié et un total à reverser ou à rembourser.
5. Tracer l'ajustement et verrouiller la période.

> **Décision D5 :** PrimeMAT doit-il démarrer avec l'option A (plus simple, conforme aux cumuls) ou attendre la validation de l'option B par la DGI ? Recommandation : **A au démarrage**, B en phase 2 après validation écrite.


### 4.4 État 301 — déclaration annuelle DGI

**Nature :** état informatif annuel des rémunérations versées et de l'ITS retenu. **Ce n'est pas un paiement.**

**Qui :** tout particulier, société ou association occupant des employés, commis, ouvriers ou auxiliaires.

**Seuil :** pour un salarié payé par un seul employeur, déclaration obligatoire si la rémunération annuelle, avantages en nature compris, **dépasse 235 000 FCFA** (CGI art. 128). Le seuil ne s'applique pas aux fonctions multi-employeurs (membres de conseils, commissaires aux comptes, représentants de commerce, etc.).

**Échéances (CGI art. 127) :**

- **30 juin** pour les entreprises soumises à la certification de leurs comptes par un commissaire aux comptes ;
- **30 mai** pour les autres entreprises, particuliers et associations.

**Contenu par salarié (CGI art. 127) :**

1. nom, prénoms, emploi et adresse ;
2. montant des traitements, salaires et rétributions payés, en argent ou en nature, **avant et après déduction des retenues pour la retraite** ;
3. montant des retenues ITS ;
4. période couverte si elle est inférieure à l'année ;
5. nombre d'enfants à charge déclaré ;
6. montant des indemnités pour frais d'emploi ou de service ;
7. numéro CNPS.

**Liste complémentaire des salariés partis définitivement :** date de départ, salaire d'activité, durée du préavis et du congé, nature et montant de toutes les rémunérations perçues au départ.

**Dépôt :** les entreprises DGE/DME déposent sur papier **et** sur support magnétique ou par internet ; en cas de discordance, la version papier fait foi. Les autres doivent vérifier leur mode de dépôt sur e-impôts.

**Sanction de retard (source secondaire, LPF art. 170, à confirmer) :** amende de **1 000 000 FCFA**, majorée de **100 000 FCFA par mois** ou fraction de mois ; après trois mois, une seconde amende de **2 000 000 FCFA**, majorée de **200 000 FCFA par mois**, se cumule.

> **Ne pas confondre avec l'état récapitulatif de la contribution des employeurs**, dû le **30 avril** (CGI art. 140). C'est un autre document.

### 4.5 DISA — déclaration individuelle des salaires annuels

**Nature :** déclaration annuelle à la CNPS, salarié par salarié, qui alimente la carrière et les droits à la retraite.

**Échéance :** **31 mars** de l'année qui suit l'exercice, accompagnée de la **DASC** et, le cas échéant, du titre de paiement.

**Contenu par salarié (formulaire EN-GIC-11) :**

- nom, prénoms, numéro CNPS, année de naissance ;
- date d'embauche et date de départ éventuelle ;
- type de salarié : horaire (H), journalier (J) ou mensuel (M) ;
- nombre d'heures, de jours ou de mois travaillés, **congé annuel compris** ;
- salaires bruts annuels **non plafonnés**, y compris tout avantage ;
- salaires annuels soumis à l'assurance maternité, aux prestations familiales et aux AT/MP (une seule colonne, plafond commun de 75 000/mois) ;
- salaires annuels soumis à la retraite (plafond 3 375 000/mois) ;
- branches au titre desquelles l'entreprise cotise : PF, AT, AV, AM ;
- observations.

**Plafonds annuels à retenir :**

| Branche | Plafond mensuel | Plafond annuel |
|---|---:|---:|
| Retraite | 3 375 000 | **40 500 000** |
| PF / maternité / AT | 75 000 | **900 000** |

> Le plafond annuel est la **somme des plafonds mensuels effectivement applicables** (mois travaillés, entrées/sorties, temps partiel). Il ne faut pas plafonner le cumul annuel d'un seul coup.

**Dépôt :** e-DISA / e-CNPS, fichier Excel non protégé ; la DASC reste sur papier, signée et cachetée.

**Sanction :** défaut de DISA = **10 % du montant total mensuel des cotisations dues** (CPS art. 30), plus suspension des attestations de mise à jour.

### 4.6 DASC — déclaration annuelle des salaires et des cotisations

**Nature :** complément indispensable à la DISA ; elle fait les comptes de l'entreprise, pas le détail par salarié.

**Logique :**

| Total | Contenu |
|---|---|
| Total I | Cotisations déclarées mois par mois ou trimestre par trimestre |
| Total II | Paiements effectivement versés |
| Total III | Cotisations annuelles recalculées par régime (PF, maternité, AT, retraite) |
| Total IV | Régularisation = Total III − Total I |
| Total V | Solde de l'exercice = Total I − Total II |
| **À payer** | **Total IV + Total V** |

- Si le solde est créditeur, son utilisation est soumise à l'accord préalable de la CNPS.
- La DASC **ne remplace pas** l'appel de cotisations du 4e trimestre ou de décembre.
- Elle sépare la maternité des prestations familiales, même si la DISA les regroupe.
- **La CMU ne figure ni dans la DISA ni dans la DASC.**


### 4.7 FDFP — taxes et plan de formation

**Deux taxes à intégrer dans la paie :**

| Taxe | Taux | Base | Part salariale |
|---|---:|---|---:|
| Taxe d'apprentissage | 0,40 % | Brut imposable | 0 |
| Taxe additionnelle formation continue | 1,20 % | Brut imposable | 0 |
| **Total FDFP** | **1,60 %** | | **0** |

**Paiement :** mêmes conditions et sûretés que la contribution employeur (CGI art. 143 et 146) : mensuel, avec la déclaration DGI, aux échéances 10/15/20 ou 15.

**Plan de formation :** processus distinct, non inclus dans le calcul de paie. Pour 2026, la date limite de dépôt des plans de formation sur FDFP Connect a été reportée au **30 novembre 2026** (source secondaire). Les remboursements et exonérations éventuelles ne modifient pas les taxes dues sur le bulletin : ils se traitent en subvention/remboursement.

### 4.8 Calendrier de conformité

| Échéance | Déclaration | Organisme | Nature |
|---|---|---|---|
| 10 / 15 / 20 du mois suivant | ITS + CN + taxes FDFP + CE expatrié | DGI | Paiement |
| 15 du mois suivant (ou du trimestre) | CNPS + CMU | CNPS | Paiement |
| 15 février (ou 10/15/20) | Régularisation annuelle ITS | DGI | Paiement / remboursement |
| 31 mars | DISA + DASC | CNPS | Déclaration + régularisation |
| 30 avril | État récapitulatif de la contribution employeur | DGI | Déclaration |
| 30 mai | État 301 — entreprises non certifiées, particuliers, associations | DGI | Informatif |
| 30 juin | État 301 — entreprises certifiées | DGI | Informatif |
| 30 novembre 2026 | Plan de formation FDFP Connect | FDFP | Formation (hors paie) |

**Rappel :** les dates tombant un week-end ne sont pas automatiquement reportées. Déposer le vendredi précédent.

### 4.9 Sanctions et intérêts

| Manquement | Sanction | Source |
|---|---|---|
| ITS reversé hors délai | Intérêt de **10 % + 1 % par mois** | LPF art. 161 |
| Déclaration ITS insuffisante | Majoration de 30 %, 60 % ou 150 % | LPF art. 162 |
| Défaut de déclaration / taxation d'office | Majoration de 100 % | LPF art. 163 |
| Rétention d'ITS non reversé > 6 mois | Amende de 500 000 à 10 000 000 F + 1 à 5 ans d'emprisonnement | LPF art. 174 |
| État 301 en retard | 1 000 000 F + 100 000 F/mois ; puis 2 000 000 F + 200 000 F/mois | LPF art. 170 (à confirmer) |
| DISA manquante | **10 %** du montant mensuel des cotisations | CPS art. 30 |
| Cotisations CNPS en retard | Majoration de retard (0,05 % selon le guide) | Guide CNPS |
| FDFP en retard | Mêmes sûretés que la contribution employeur | CGI art. 143/146 |

### 4.10 Données minimales à fiabiliser avant déclaration

1. **Numéro CNPS** de chaque salarié (obligatoire sur DISA et État 301).
2. **Numéro CMU** et date d'enrôlement.
3. **Situation familiale** et dates de naissance des enfants.
4. **Conjoint couvert** ou non par la CMU.
5. **Date d'embauche**, **date de départ**, **type de contrat**.
6. **Taux AT/MP** notifié à l'entreprise.
7. **Régime fiscal** : centre des impôts, DGE ou DME, secteur.
8. **Option FDFP** et plan de formation.
9. **Comptes comptables** validés.
10. **Cumuls annuels** ITS/CNPS rapprochés des déclarations mensuelles.


---

## 5. Analyse d'écart avec le module actuel

### 5.1 Écarts bloquants

| # | Constat dans le code | Attendu | Impact |
|---|---|---|---|
| G1 | `DEFAULT_PAYROLL_SETTINGS["cnps_employer_rate"] = 15.45` appliqué à `min(BRUT, 45×SMIG)` | 7,7 % sur 3 375 000 + 5 % + 0,75 % + AT sur 75 000 | **Cotisations employeur surévaluées** ; DASC fausse |
| G2 | Aucune ligne CMU | 1 000/personne/mois, 50/50 | **Salarié et employeur non conformes** |
| G3 | Aucune ligne FDFP / contribution nationale | 2,8 % local, 12 % expat | **Déclaration DGI incomplète** |
| G4 | `gross` = somme `BASE` + `PRIME` | `BRUT_PAYE`, `BRUT_IMPOSABLE`, `BRUT_SOCIAL` séparés | **ITS et taxes calculés sur une mauvaise base** |
| G5 | Pas de plancher CNPS au SMIG | Base minimale 75 000 | **Sous-cotisation pour les bas salaires** |
| G6 | Pas de champ expatrié | CE 9,2 % + CN/FDFP | **Expatriés non conformes** |

### 5.2 Écarts de déclaration

| # | Constat | Attendu |
|---|---|---|
| D1 | `declaration_service` ne produit que CNPS et ITS | Ajouter CMU, FDFP, CN, CE expatrié |
| D2 | Bordereau CNPS agrégé par registre, sans branches | Détail retraite / PF / maternité / AT |
| D3 | Pas d'État 301 | Génération annuelle + liste des sortants |
| D4 | Pas de DISA | Génération annuelle par salarié, avec plafonds |
| D5 | Pas de DASC | Régularisation annuelle I/II/III/IV/V |
| D6 | Pas de régularisation ITS de février | État de régularisation + ajustement |
| D7 | Pas de statut « généré / déposé / payé » | Suivi de conformité et audit |
| D8 | Pas d'export Excel/CSV des déclarations | Exports exploitables par le cabinet |

### 5.3 Écarts de paramétrage

| # | Constat | Attendu |
|---|---|---|
| P1 | Paramètres JSON uniques, sans date d'effet | Table de paramètres versionnée |
| P2 | `tax_parts` dérivé de la situation + enfants | OK pour les cas standards ; enfant handicapé et cas particuliers (1,5 part, adoption, invalidité) non gérés |
| P3 | Pas de table famille | Table `employee_family_members` |
| P4 | Pas de taux AT par entreprise | Champ `at_rate` + notification CNPS |
| P5 | Pas de régime fiscal (centre/DGE/DME) | Champ entreprise + échéancier |
| P6 | Pas de date d'effet des taux | `effective_from` / `effective_to` |

### 5.4 Écarts comptables

| # | Constat | Attendu |
|---|---|---|
| C1 | `post_payslip` crédite `social_charges` pour tout | Ventilation 431/433/447 |
| C2 | Charges patronales débitées sur 661 | 664100/664200 (charges sociales) |
| C3 | Pas de compte CMU | 433300 ou 431800 |
| C4 | Pas de compte FDFP | 433000 ou 447800 |
| C5 | Pas de compte contribution nationale | 447300/447400 |
| C6 | Pas d'écriture de paiement des dettes | Règlement CNPS/DGI/FDFP/CMU |

### 5.5 Ce qui est déjà bon

- Le moteur de règles est **data-driven** et sécurisé (AST, pas d'`eval`).
- Le barème ITS 2026 et la RICF sont correctement implémentés pour les cas standards.
- La CNPS salarié est plafonnée à 45 × SMIG.
- Les lots de paie sont atomiques depuis la correction P-01.
- La comptabilisation est idempotente (`source_type/source_id`).
- Le multi-tenant et l'audit sont en place.
- Les bulletins PDF et les exports existent.

### 5.6 Conclusion de l'écart

Le module est **structurellement bon** mais **paramétré avec une règle CNPS simplifiée** et **incomplet sur les prélèvements et déclarations ivoiriens**. La correction P0 la plus urgente n'est pas la CMU : c'est le **plafond CNPS des branches PF/maternité/AT**, qui fausse tous les bulletins au-dessus de 75 000 FCFA de brut.


---

## 6. Architecture cible

### 6.1 Principes

1. **Data-driven** : taux, plafonds et barèmes en base, jamais codés en dur.
2. **Versionné** : chaque paramètre a une date d'effet et une source.
3. **Assiettes séparées** : payé, imposable, social.
4. **Traçable** : chaque bulletin conserve la version des paramètres et un snapshot de calcul.
5. **Multi-tenant** : toutes les nouvelles tables héritent de `TenantMixin`.
6. **Idempotent** : déclarations et écritures rejouables sans doublon.
7. **Non destructif** : les paies validées/payées ne sont jamais recalculées silencieusement.

### 6.2 Modèle de données

#### Entreprise (`companies`)

| Champ | Type | Rôle |
|---|---|---|
| `payroll_country` | string | `CI` par défaut |
| `cnps_employer_number` | string | Matricule CNPS |
| `cmu_employer_number` | string | Identifiant CMU |
| `fdfp_number` | string | Identifiant FDFP |
| `dgi_center` | string | Centre des impôts / DGE / DME |
| `taxpayer_sector` | string | Industrie, commerce, services |
| `certified_accounts` | boolean | Échéance État 301 au 30 juin |
| `cnps_periodicity` | string | `monthly` ou `quarterly` |
| `at_rate` | numeric | Taux AT/MP notifié |

#### Employé (`employees`)

| Champ | Type | Rôle |
|---|---|---|
| `nationality` | string | Détermination local/expatrié |
| `is_expatriate` | boolean | CE 9,2 % |
| `expatriate_contract_ref` | string | Référence AEJ / contrat |
| `cmu_number` | string | Numéro CMU |
| `cmu_enrollment_date` | date | Date d'enrôlement |
| `cmu_spouse_covered` | boolean | Conjoint couvert |
| `first_job_date` | date | Exonération CN 2 ans |
| `disabled_since` | date | Exonération CN/FDFP 5 ans |
| `tax_parts` | numeric | Déjà présent |
| `tax_parts_override` | boolean | Saisie manuelle |

#### Famille (`employee_family_members`) — nouvelle table

| Champ | Type | Rôle |
|---|---|---|
| `employee_id` | FK | Salarié |
| `relationship` | string | `spouse`, `child` |
| `birth_date` | date | Âge, majorité, 21 ans |
| `is_dependent` | boolean | Part fiscale |
| `is_disabled` | boolean | +1 part, exonération |
| `is_cmu_covered` | boolean | CMU |
| `cnps_number` | string | Si applicable |

#### Paramètres (`payroll_tax_parameters`) — nouvelle table

| Champ | Type | Rôle |
|---|---|---|
| `code` | string | `CNPS_RET_SAL`, `CMU_RATE`, `ITS_BRACKET_1`… |
| `value` | numeric / json | Valeur |
| `unit` | string | `percent`, `amount`, `json` |
| `effective_from` | date | Date d'effet |
| `effective_to` | date | Fin d'effet |
| `source` | string | Texte / URL |
| `version` | string | Version de jeu |

#### Bulletin (`payslips`) — colonnes à ajouter

| Champ | Type | Rôle |
|---|---|---|
| `gross_pay` | numeric | Brut payé |
| `taxable_gross` | numeric | Brut imposable |
| `social_gross` | numeric | Brut social |
| `cnps_retirement_base` | numeric | Base plafonnée retraite |
| `cnps_other_base` | numeric | Base plafonnée PF/AM/AT |
| `cmu_covered_persons` | integer | Personnes couvertes |
| `cmu_employee` | numeric | Part salariale |
| `cmu_employer` | numeric | Part employeur |
| `employer_taxes` | numeric | CN + FDFP + CE |
| `total_employer_contributions` | numeric | CNPS + CMU + taxes |
| `rate_version_id` | FK | Version des paramètres |
| `calculation_snapshot` | json | Détail des calculs |

Le champ `gross` existant peut rester comme **brut payé** pour compatibilité, avec `gross_pay` en alias explicite. Ne pas casser les écrans actuels.

#### Déclarations (`payroll_declarations`) — nouvelle table

| Champ | Type | Rôle |
|---|---|---|
| `declaration_type` | string | `ITS_MONTHLY`, `CNPS_MONTHLY`, `CMU_MONTHLY`, `FDFP_MONTHLY`, `ITS_ANNUAL`, `STATE_301`, `DISA`, `DASC` |
| `fiscal_year` | integer | Année |
| `period_id` | FK nullable | Mois / trimestre |
| `status` | string | `draft`, `generated`, `filed`, `paid`, `closed` |
| `due_date` | date | Échéance |
| `filed_at` | datetime | Dépôt |
| `paid_at` | datetime | Paiement |
| `total_employee` | numeric | Part salariale |
| `total_employer` | numeric | Part employeur |
| `total_due` | numeric | Total |
| `payload` | json | Données de la déclaration |
| `file_path` | string | PDF/Excel généré |

#### Lignes de déclaration (`payroll_declaration_lines`)

| Champ | Type | Rôle |
|---|---|---|
| `declaration_id` | FK | Déclaration |
| `employee_id` | FK nullable | Salarié |
| `branch` | string | `RET`, `PF`, `MAT`, `AT`, `CMU`, `ITS`, `CN`, `TAP`, `TFP`, `CE` |
| `base` | numeric | Assiette |
| `rate` | numeric | Taux |
| `employee_amount` | numeric | Part salariale |
| `employer_amount` | numeric | Part employeur |
| `metadata` | json | Détails (parts, personnes, etc.) |

### 6.3 Paramétrage

Deux niveaux :

1. **Paramètres société** : numéros CNPS/CMU/FDFP, centre DGI, secteur, taux AT, périodicité, comptes comptables.
2. **Paramètres de taux versionnés** : SMIG, plafonds, taux CNPS, CMU, ITS, RICF, taxes employeur.

L'écran « Paramètres de paie » doit être scindé en onglets :

- **Identifiants** : CNPS, CMU, FDFP, DGI.
- **CNPS** : taux et plafonds par branche.
- **CMU** : forfait, ayants droit, limite enfants.
- **ITS** : barème, RICF, parts.
- **Taxes employeur** : CN, TAP, TFP, CE expatrié.
- **Échéancier** : centre/DGE/DME, certifié, périodicité CNPS.
- **Comptabilité** : comptes de dettes et de charges.

Chaque modification doit créer une **nouvelle version** avec date d'effet, jamais écraser l'ancienne.


### 6.4 Évolution du moteur de règles

Le moteur actuel gère `fixed`, `percentage`, `scale`, `formula`. Il suffit de l'étendre avec des **drapeaux** et des **bases nommées** :

| Champ ajouté à `PayrollRule` | Type | Rôle |
|---|---|---|
| `base_code` | string | `BRUT_IMPOSABLE`, `BASE_RETRAITE`, `BASE_AUTRES`, `CMU_PERSONS` |
| `is_taxable` | boolean | Entre dans `BRUT_IMPOSABLE` |
| `is_social` | boolean | Entre dans `BRUT_SOCIAL` |
| `is_cmu` | boolean | Ligne CMU |
| `is_employer_tax` | boolean | Ligne de taxe employeur |
| `liability_account` | string | Compte de dette |
| `expense_account` | string | Compte de charge |

**Séquence de règles recommandée :**

| Seq | Code | Catégorie | Base / formule |
|---:|---|---|---|
| 10 | `SALAIRE_BASE` | BASE | `SALAIRE_BASE` |
| 20 | `PRIMES_IMPOSABLES` | PRIME | `INPUTS_TOTAL` |
| 25 | `TRANSPORT_EXO` | EXO | montant non imposable |
| 30 | `BRUT_IMPOSABLE` | BASE | somme des lignes imposables |
| 35 | `BRUT_SOCIAL` | BASE | somme des lignes sociales |
| 40 | `CNPS_RET_SAL` | COTIS | `min(max(BRUT_SOCIAL, SMIG), 3375000) * 6.3/100` |
| 42 | `CMU_SAL` | COTIS | `500 * ADULTES + 500 * min(ENFANTS,6) + 1000 * max(0, ENFANTS-6)` |
| 50 | `ITS_BRUT` | IMPOT | `scale(BRUT_IMPOSABLE)` |
| 52 | `RICF` | IMPOT | `-min(ITS_BRUT, max(0, PARTS-1)*2*RICF_HALF)` |
| 60 | `CNPS_RET_PAT` | PATRONAL | `min(max(BRUT_SOCIAL, SMIG), 3375000) * 7.7/100` |
| 62 | `CNPS_PF_PAT` | PATRONAL | `min(max(BRUT_SOCIAL, SMIG), 75000) * 5/100` |
| 64 | `CNPS_MAT_PAT` | PATRONAL | `min(max(BRUT_SOCIAL, SMIG), 75000) * 0.75/100` |
| 66 | `CNPS_AT_PAT` | PATRONAL | `min(max(BRUT_SOCIAL, SMIG), 75000) * AT_RATE/100` |
| 68 | `CMU_PAT` | PATRONAL | `500 * ADULTES + 500 * min(ENFANTS,6)` |
| 70 | `CN_PAT` | PATRONAL | `BRUT_IMPOSABLE * 1.2/100` |
| 72 | `TAP_PAT` | PATRONAL | `BRUT_IMPOSABLE * 0.4/100` |
| 74 | `TFP_PAT` | PATRONAL | `BRUT_IMPOSABLE * 1.2/100` |
| 76 | `CE_EXPAT_PAT` | PATRONAL | `BRUT_IMPOSABLE * 9.2/100` si expatrié |
| 90 | `NET_A_PAYER` | NET | `BRUT_PAYE - retenues` |

**Nouvelles variables de contexte :**

- `BRUT_PAYE`, `BRUT_IMPOSABLE`, `BRUT_SOCIAL` ;
- `BASE_RETRAITE`, `BASE_AUTRES` ;
- `CMU_ADULTES`, `CMU_ENFANTS`, `CMU_PERSONNES` ;
- `PARTS`, `RICF_HALF`, `SMIG`, `AT_RATE` ;
- `IS_EXPATRIATE`, `FIRST_JOB`, `DISABLED`, `CMU_EXEMPT`.

**Sécurité :** conserver l'évaluateur AST whitelisté. Ne jamais introduire `eval()` ni de formule Python libre.

### 6.5 Services et API

| Service | Rôle |
|---|---|
| `PayrollTaxService` | Calcule bases, CNPS, CMU, ITS, taxes employeur |
| `CmuService` | Détermine les personnes couvertes à partir de la table famille |
| `PayrollDeclarationService` | Étendu : CNPS, ITS, CMU, FDFP, CN, CE |
| `AnnualDeclarationService` | Régularisation ITS, État 301, DISA, DASC |
| `ComplianceCalendarService` | Échéances, statuts, alertes |
| `PayrollPostingService` | Ventilation comptable par dette |

**Routes proposées :**

```text
GET  /payroll/declarations/monthly?period_id=&type=ITS|CNPS|CMU|FDFP
GET  /payroll/declarations/monthly/{type}/pdf
GET  /payroll/declarations/monthly/{type}/xlsx
GET  /payroll/declarations/annual?year=&type=ITS_REG|STATE_301|DISA|DASC
GET  /payroll/declarations/annual/{type}/pdf
GET  /payroll/declarations/annual/{type}/xlsx
POST /payroll/declarations/{id}/file
POST /payroll/declarations/{id}/pay
GET  /payroll/compliance/calendar?year=
GET  /payroll/compliance/alerts
```

**Permissions à ajouter :** `declaration:view`, `declaration:generate`, `declaration:file`, `declaration:pay`, `payroll_settings:edit`.

### 6.6 Comptabilisation

**Écriture de validation du bulletin :**

| Débit | Crédit | Libellé |
|---|---|---|
| 661100 / 662000 | | Brut payé (national / expatrié) |
| 664100 / 664200 | | Charges patronales CNPS + CMU |
| 641000 / 664xxx | | Taxes sur salaires (CN, FDFP, CE expatrié) |
| | 422000 | Net à payer |
| | 431300 | CNPS retraite (salarié + employeur) |
| | 431100 | Prestations familiales |
| | 431200 | AT/MP |
| | 431800 | Maternité / autres CNPS |
| | 433300 | CMU |
| | 447200 | ITS |
| | 447300 / 447400 | Contribution nationale |
| | 433000 ou 447800 | FDFP (apprentissage + formation) |
| | 447800 | CE expatrié |

**Écriture de paiement des dettes :**

```text
D 431xxx / 433xxx / 447xxx  (dettes)
C 521000 (banque) ou 571000 (caisse)
```

**Règle :** le total débit = total crédit, et chaque dette est soldée par nature. Ne pas utiliser un seul compte 431000 pour tout.


### 6.7 Frontend

| Écran | Contenu |
|---|---|
| `payroll/settings` | Onglets Identifiants, CNPS, CMU, ITS, Taxes, Échéancier, Comptabilité |
| `payroll/employees/[id]` | Situation familiale, ayants droit CMU, expatrié, premier emploi, handicap |
| `payroll/payslips/[id]` | Détail brut payé / imposable / social, CNPS par branche, CMU, ITS, taxes |
| `payroll/declarations` | Déclarations mensuelles et annuelles, statuts, échéances, téléchargements |
| `payroll/compliance` | Calendrier, alertes, retards, taux AT, échéances à venir |
| `payroll/family` | Table des ayants droit (conjoint, enfants, âge, handicap, CMU) |

**Composants attendus :**

- badge de statut `draft / generated / filed / paid / late` ;
- bouton « Générer PDF », « Générer Excel », « Marquer déposé », « Marquer payé » ;
- alerte si un salarié n'a pas de numéro CNPS ou CMU ;
- alerte si le taux AT n'est pas renseigné ;
- comparaison des cumuls annuels ITS/DISA.

### 6.8 Sécurité, audit et conservation

- Les données de paie sont sensibles : restreindre `payslip:view` et `declaration:view` aux rôles RH/paie/comptable.
- Journaliser : génération, dépôt, paiement, modification de taux, changement de situation familiale.
- Conserver les PDF et fichiers générés pendant la durée légale (10 ans recommandé).
- Ne pas exposer les numéros CNPS/CMU dans les logs.
- Verrouiller les périodes déclarées : un bulletin validé/payé ne doit plus être recalculé sans écriture de correction.

---

## 7. Plan d'intégration

### 7.1 Lots, livrables et effort

| Lot | Tâches | Livrables | Effort |
|---|---|---|---:|
| **0. Cadrage** | Valider taux, AT, régime DGI, comptes, méthode annuelle | Fiche de paramètres signée | 2 j/h |
| **1. Assiettes + CNPS + CMU** | Colonnes `taxable_gross`, `social_gross`, bases, règles CNPS par branche, table famille, CMU | Migration, moteur, tests | 6-8 j/h |
| **2. Taxes employeur** | CN, TAP, TFP, CE expatrié, comptabilisation ventilée | Règles, comptes, écritures | 4-5 j/h |
| **3. Déclarations mensuelles** | DGI (ITS + taxes), CNPS par branche, CMU, FDFP | Services, PDF/Excel, statuts | 4-5 j/h |
| **4. Déclarations annuelles** | Régularisation ITS, État 301, DISA, DASC | Services, contrôles, exports | 6-8 j/h |
| **5. Frontend + conformité** | Écrans, calendrier, alertes, permissions | Pages, hooks, navigation | 4-5 j/h |
| **6. Tests + reprise** | Unitaires, intégration, parallèle, documentation | Rapport de validation | 3-4 j/h |
| **Total** | | | **29-37 j/h** |

> Fourchette resserrée : **26 à 34 j/h** si les lots 1 et 2 sont menés ensemble et si le frontend réutilise les composants existants.

### 7.2 Séquence recommandée

```text
0. Cadrage
   ↓
1. Assiettes + CNPS + CMU  ←── correction P0 immédiate
   ↓
2. Taxes employeur + comptabilité
   ↓
3. Déclarations mensuelles
   ↓
4. Déclarations annuelles
   ↓
5. Frontend + calendrier
   ↓
6. Tests + parallèle + go-live
```

### 7.3 Migration Alembic

1. Ajouter les colonnes nullable sur `employees`, `payslips`, `companies`.
2. Créer `employee_family_members`, `payroll_tax_parameters`, `payroll_declarations`, `payroll_declaration_lines`.
3. Backfill :
   - `gross_pay = gross` pour les bulletins existants ;
   - `taxable_gross` et `social_gross` = `gross` par défaut, puis corriger les bulletins futurs ;
   - `rate_version_id` = version « legacy » pour l'historique.
4. Ne jamais recalculer les bulletins `done` ou `paid`.
5. Ajouter un feature flag `payroll_p08_enabled` par entreprise.
6. Prévoir un downgrade propre.

### 7.4 Reprise des données

| Donnée | Source | Action |
|---|---|---|
| Numéro CNPS | Dossier salarié / CNPS | Obligatoire avant DISA |
| Numéro CMU | CNAM / CNPS | Obligatoire avant déclaration CMU |
| Situation familiale | Dossier RH | Vérifier parts et CMU |
| Enfants | Actes de naissance | Date de naissance, handicap |
| Taux AT | Notification CNPS | Saisir par entreprise |
| Régime DGI | DGI | Centre / DGE / DME + secteur |
| Comptes comptables | Expert-comptable | Valider 431/433/447/664 |

### 7.5 Parallèle et go-live

1. Calculer un mois en **ancien** et **nouveau** moteur, sans valider.
2. Comparer : brut, CNPS, ITS, CMU, taxes, net, coût employeur.
3. Écarts attendus : CNPS employeur (correction), CMU, taxes.
4. Faire valider par le comptable/expert paie.
5. Basculer le feature flag sur une entreprise pilote.
6. Générer les premières déclarations, les déposer, vérifier les accusés.
7. Étendre aux autres entreprises.

### 7.6 Checklist de go-live

- [ ] Taux AT notifié et saisi.
- [ ] Numéros CNPS/CMU/FDFP complets.
- [ ] Régime DGI et secteur corrects.
- [ ] Comptes comptables validés.
- [ ] Barème ITS et RICF vérifiés.
- [ ] Plafonds CNPS 75 000 / 3 375 000 vérifiés.
- [ ] CMU : personnes couvertes vérifiées.
- [ ] Taxes 2,8 / 12 % vérifiées.
- [ ] Un mois calculé en parallèle et validé.
- [ ] Déclarations témoins générées et relues.
- [ ] Sauvegarde avant migration.
- [ ] Documentation et formation des utilisateurs.


---

## 8. Tests et critères d'acceptation

### 8.1 Cas unitaires de calcul

| # | Cas | Attendu |
|---|---|---|
| T1 | 800 000, local, 1 part | ITS 144 000 ; CNPS salarié 50 400 ; CNPS employeur 67 412,50 (AT 2 %) |
| T2 | 800 000, local, 3 parts | ITS 122 000 ; net 625 600 (avec CMU 4 personnes) |
| T3 | 4 000 000, local, 2 parts | ITS 965 000 ; CNPS employeur 265 687,50 (AT 2 %) |
| T4 | 800 000, expatrié | Taxes 96 000 (12 %) dont CE 73 600 |
| T5 | 60 000, local | ITS 0 ; base CNPS 75 000 ; CNPS salarié 4 725 |
| T6 | 800 000, 2 enfants, conjoint | CMU total 4 000 ; salarié 2 000 ; employeur 2 000 |
| T7 | 7 enfants, conjoint | CMU total 9 000 ; salarié 5 000 ; employeur 4 000 |
| T8 | 800 000, premier emploi | CN exonérée ; FDFP dû ; CNPS dû |
| T9 | 800 000, handicapé | CN + FDFP exonérés ; CNPS dû |
| T10 | 2025, période mai-décembre | CMU = 0 (si paramètre zéro cotisation) |
| T11 | 100 000, 5 parts, RICF > ITS | ITS net = 0, jamais négatif |
| T12 | 60 000, temps partiel | Plancher proratisé (à valider CNPS) |

### 8.2 Cas de déclarations

| # | Cas | Attendu |
|---|---|---|
| D1 | Bordereau CNPS 800 000 | Retraite 6,3/7,7 sur 800 000 ; PF/AM/AT sur 75 000 |
| D2 | État ITS 800 000 | ITS 144 000 (1 part) ou 122 000 (3 parts) |
| D3 | Déclaration CMU 4 personnes | 4 000, dont 2 000/2 000 |
| D4 | Déclaration FDFP 800 000 | TAP 3 200 ; TFP 9 600 ; total 12 800 |
| D5 | DISA 4 000 000 sur 12 mois | Base retraite annuelle 40 500 000 ; base PF/AM/AT 900 000 |
| D6 | DASC | Total IV + Total V = solde à payer |
| D7 | État 301 | Salarié > 235 000 inclus ; salarié ≤ 235 000 exclu ; sortant listé |
| D8 | Régularisation ITS | Ajustement signé, traçable, verrouillé |

### 8.3 Tests d'intégration

- Écriture comptable équilibrée et ventilation correcte.
- Idempotence : rejouer une déclaration ne crée pas de doublon.
- Multi-tenant : une déclaration de la société A est invisible pour B.
- Verrouillage : un bulletin validé/payé ne peut pas être recalculé.
- Audit : chaque génération/dépôt/paiement est journalisé.
- PDF/Excel : les totaux du fichier égalent les totaux en base.
- Feature flag : P-08 désactivé = ancien calcul conservé.

### 8.4 Non-régression

- Les **195 tests backend** existants doivent passer.
- `test_payroll.py` (59 tests) doit passer.
- Les tests de paie actuels doivent être adaptés uniquement si le calcul CNPS change, avec justification.
- `ruff` et `type-check` frontend doivent rester propres.

### 8.5 Critères d'acceptation

1. Un bulletin local de 800 000 FCFA produit les montants des cas A.
2. Un bulletin expatrié produit 12 % de taxes.
3. La CMU est calculée par personne, pas par pourcentage.
4. La CNPS est ventilée par branche avec les bons plafonds.
5. Les déclarations mensuelles et annuelles sont générées, téléchargeables et traçables.
6. La DISA et la DASC sont cohérentes entre elles.
7. L'État 301 reprend exactement les cumuls ITS de l'année.
8. L'écriture comptable est équilibrée et ventilée.
9. Les paies historiques ne sont pas modifiées.
10. Un expert paie a validé les taux et un mois témoin.


---

## 9. Décisions à arbitrer

| # | Décision | Options | Recommandation |
|---|---|---|---|
| D1 | Corriger la CNPS immédiatement ? | Oui / attendre P-08 | **Oui**, car le calcul actuel est faux |
| D2 | Taux AT | 2 / 3 / 4 / 5 % | **Taux notifié CNPS**, jamais une valeur générique |
| D3 | Expatriés | Inclure / différer | **Inclure** le drapeau et les 12 % |
| D4 | Ayants droit CMU | Table famille / compteurs | **Table famille** |
| D5 | Régularisation ITS | Option A / Option B | **A** au démarrage, B après validation DGI |
| D6 | FDFP plan de formation | Inclure / exclure | **Exclure** de P-08, traiter à part |
| D7 | Paies historiques | Recalculer / figer | **Figer**, corriger par écriture explicite |
| D8 | Comptes comptables | 433/447/664 | **Valider avec l'expert-comptable** |
| D9 | Formats de sortie | PDF / Excel / CSV | **PDF + Excel**, CSV pour le cabinet |
| D10 | Validation externe | Interne / expert paie | **Expert paie + comptable** avant go-live |

---

## 10. Annexes

### 10.1 Sources et liens

**Officiel :**

- CGI 2025 : `https://a-tla.org/sites/default/files/2025-11/Ivory%20Coast-Code-General-Des-Impots-2025.pdf`
- DGI, *Le système fiscal ivoirien*, p. 34-36 : `https://www.dgi.gouv.ci/assets/documents/EBOOK/LE_SYTEME_FISCAL_IVOIRIEN/files/basic-html/page34.html`
- DGI, note n° 00026 du 03/01/2024 (ITS/contribution employeur) : dossier `DOCTRINE FISCALE 2024` du site DGI.
- DGI, *Impôts et taxes en Côte d'Ivoire* : `https://www.dgi.gouv.ci/assets/documents/IMPOTS%20ET%20TAXES%20EN%20COTE%20D%27IVOIRE%20.pdf`
- DGI, *Calendrier des obligations fiscales* : `https://www.dgi.gouv.ci/assets/documents/CALENDRIER.pdf`
- CNPS, *Guide employeur* : `https://www.cnps.ci/wp-content/uploads/2021/04/GUIDE-EMPLOYEUR.pdf`
- CNPS, communiqué plafonds 2023 : `https://www.cnps.ci/wp-content/uploads/2023/01/NOUVEAU-PLAFOND-DES-COTISATIONS-SOCIALES-DE-LA-CNPS.pdf`
- CNPS, formulaire DISA : `https://www.cnps.ci/wp-content/uploads/2021/10/DECLARATION-INDIVIDUELLE-DES-SALAIRES-ANNUELS-DISA-version-04.pdf`
- CNPS, formulaire DASC : `https://www.cnps.ci/wp-content/uploads/2021/10/DECLARATION-ANNUELLE-DES-SALAIRES-ET-DES-COTISATIONS-version-05.pdf`
- Service public, CMU : `https://servicepublic.gouv.ci/accueil/detaildemarcheparticulier/3/189/`

**Secondaire :**

- Izi Paie, État 301 / DISA / DASC : `https://izipaie.com/ressources/etat-301-disa-cote-divoire`
- AfricaPaieRH, cotisations : `https://africapaierh.com/juridique/cote-divoire/cotisations-sociales/`
- AfricaPaieRH, ITS : `https://africapaierh.com/juridique/cote-divoire/impot-sur-salaire/`
- OpenAccountants, payroll : `https://www.openaccountants.com/skills/ivory-coast-payroll`
- Weplanify, ITS : `https://weplanify.io/blog/calcul-its-cote-divoire`
- Jatè, ITS : `https://jate.ci/guides/calcul-its-cote-divoire/`
- CAF SARL-U, FDFP : `https://cafsarlu.com/qui-cotise-pour-une-formation-professionnelle-continue-en-cote-divoire/`
- AIP, CMU 2026 : `https://www.aip.ci/cote-divoire-aip-cmu-le-ministre-adama-camara-annonce-le-passage-a-la-cotisation-des-2026/`


### 10.2 Glossaire

| Sigle | Signification |
|---|---|
| AT/MP | Accidents du travail et maladies professionnelles |
| CE | Contribution employeur |
| CGI | Code général des impôts |
| CMU | Couverture maladie universelle |
| CN | Contribution nationale |
| CNAM | Caisse nationale d'assurance maladie |
| CNPS | Caisse nationale de prévoyance sociale |
| DASC | Déclaration annuelle des salaires et des cotisations |
| DGI | Direction générale des impôts |
| DISA | Déclaration individuelle des salaires annuels |
| FDFP | Fonds de développement de la formation professionnelle |
| ITS | Impôt sur les traitements et salaires |
| PF | Prestations familiales |
| RICF | Réduction d'impôt pour charges de famille |
| SMIG | Salaire minimum interprofessionnel garanti |
| TAP | Taxe d'apprentissage |
| TFP | Taxe de formation professionnelle continue |

### 10.3 Ce que ce document ne tranche pas

- La formule officielle de la régularisation annuelle ITS.
- Le taux AT/MP de l'entreprise.
- Les comptes comptables définitifs.
- Le format exact du fichier DISA attendu par la CNPS.
- L'opportunité d'intégrer le plan de formation FDFP.
- La rétroactivité sur les paies 2024-2026.

### 10.4 Journal d'implémentation

| Lot | État | Détail |
|---|---|---|
| P-08.1 | **Livré** | Tables `payroll_parameter_sets` / `payroll_parameters`, seed `ci_2026.json`, service versionné, API, écran Paramètres |
| P-08.2 | **Livré** | Assiettes séparées, CNPS par branche, CMU, contribution nationale, FDFP, CE expatrié, comptabilisation ventilée |
| P-08.3 | **Livré** | Déclarations CNPS/ITS/CMU/FDFP/DGI, exports PDF/Excel, statuts généré/déposé/payé et lignes figées dans `payroll_declaration_lines` au moment de la génération |
| P-08.4 | **Livré** | Régularisation ITS, État 301, DISA, DASC : JSON, écran annuel, exports PDF/Excel ; méthode ITS à valider avec la DGI |
| P-08.5 | **Livré** | Dashboard conformité (alertes CNPS/CMU/AT, échéances CNPS/DGI) sur le hub Paie |
| P-08.6 | **En cours** | 196 tests backend, 94 contrôles Paie, test de versionnement OK ; validation experte à faire |

**Prochaine étape recommandée :** faire valider les taux, les comptes, la méthode de régularisation ITS et un mois témoin par l'expert paie ; implémenter les formats officiels DISA/DASC si la CNPS les exige, puis valider la restauration PostgreSQL sur une base cible.

---

*Document de recherche et de conception généré pour PrimeMAT ERP. Les sources secondaires sont citées comme telles et ne remplacent pas la validation des organismes.*

