# Documentation — Défi Okoye vs Natasha : Prédire l'issue d'un duel avec la Data et l'IA

## 1. Le défi : qui gagnerait vraiment, et pourquoi ?

Imagine deux légendes de l'univers Marvel face à face : **Okoye**, générale des Dora Milaje, maîtresse de la lance en vibranium et gardienne du trône du Wakanda, contre **Natasha Romanoff (Black Widow)**, espionne d'élite, experte en infiltration et en combat rapproché.

Sur le papier, tout le monde a un avis. Dans les bars, sur les forums ou entre amis, on entend tout et son contraire : *« Okoye a l'allonge et la discipline militaire »*, *« Natasha est plus furtive et imprévisible »*, *« ça dépend du lieu et de l'effet de surprise »*.

Le défi de ce projet est simple à comprendre dès 12 ans : **construire un arbitre numérique honnête, reproductible et logique**, capable d'estimer l'issue d'un duel à partir de caractéristiques chiffrées et du contexte du combat — sans tricher, sans inventer de résultats, et en respectant une règle de bon sens absolue : **si la probabilité qu'Okoye batte Natasha est de 54 %, alors la probabilité que Natasha batte Okoye doit être de 46 %** (le total fait toujours 100 %).

---

## 2. Les briques du projet : concepts Data & IA expliqués simplement

Pour transformer des discussions de fans en un outil fiable, le projet est découpé en **6 briques**. À chaque brique, tu trouveras l'idée derrière le concept et ce que nos vrais résultats ont révélé.

### Brique 1 — La conteneurisation (Docker + Makefile)
* **Concept :** **Docker** place la base de données et le code dans des « boîtes » isolées et identiques sur n'importe quel ordinateur. Le **`Makefile`** est un panneau de commandes qui enchaîne les actions sans faute de frappe.
* **Ce que ça donne chez nous :** le pipeline tourne de bout en bout dans le même environnement, et nos sauvegardes sont figées (ex. `backups/_20261228_061619.sql`).
* **Comment l'interpréter :** ce n'est pas un gage que l'IA est « géniale », c'est la garantie que **personne ne peut cacher un bug derrière un « ça marchait sur mon PC »**.

### Brique 2 — La base relationnelle et le sas de staging (`stg_*` → `prod`)
* **Concept :** une **base de données** (PostgreSQL) range l'information dans des tableaux reliés entre eux (personnages, statistiques, duels, contextes). Le **staging** est une salle de tri avant la mise en rayon (**production**), et un **`UPSERT`** met à jour une fiche existante sans créer de doublon.
* **Ce que ça donne chez nous :** après nettoyage des 5 lignes de test initiales (`m01`–`m05`), nous avons promu **30 personnages**, **30 fiches de stats** et **22 duels ciblés** sans rejet.
* **Comment l'interpréter :** la fondation est propre et traçable ; si une ligne est fausse, on sait d'où elle vient.

### Brique 3 — Les garde-fous qualité (DQ Gates)
* **Concept :** des **contrôles qualité automatiques** vérifient l'hygiène des données avant tout calcul : pas de mélange d'univers, pas de doublons sur le même duel/contexte, pas de statistiques rattachées au mauvais personnage, et symétrie respectée.
* **Ce que ça donne chez nous :**
  * `DQ-1` (décalages d'univers) : **0**
  * `DQ-2` (paires dupliquées) : **0**
  * `DQ-3` (incohérences stats/personnage) : **0**
  * `DQ-4` (ruptures de symétrie) : **0**
* **Comment l'interpréter :** le feu est au vert sur la cohérence des données. Un modèle peut encore se tromper sur le fond, mais il ne calcule pas sur une base cassée.

### Brique 4 — La matrice de features et l'antisymétrie
* **Concept :** une **feature** est un indice chiffré utile au modèle. Ici, on utilise des **écarts différentiels** (stat du combattant 1 moins stat du combattant 2) et on duplique chaque duel dans le sens inverse (**symétrisation**).
* **Ce que ça donne chez nous :** une matrice de **44 lignes × 35 colonnes**, avec une erreur d'antisymétrie de **`2.22e-16`** (zéro à la précision machine près).
* **Comment l'interpréter :** le modèle n'a pas de « chouchou » caché dans l'ordre d'écriture du duel.

### Brique 5 — La régression logistique antisymétrique et la standardisation
* **Concept :** la **régression logistique** transforme des écarts de compétences en probabilité entre `0` et `1`. On enlève l'ordonnée à l'origine (`fit_intercept=False`) et on met les écarts à la même échelle sans les centrer (`StandardScaler(with_mean=False)`) pour garder l'équilibre exact `P(A bat B) = 1 - P(B bat A)`.
* **Ce que ça donne chez nous :** des poids positifs et lisibles sur les écarts clés : vitesse/mobilité (`+0.2300`), maîtrise du combat (`+0.1500`), combat × préparation (`+0.1454`), force (`+0.0465`), furtivité autorisée (`+0.0251`).
* **Comment l'interpréter :** le modèle a appris une hiérarchie intuitive (la mobilité et la technique comptent lourd), mais avec des amplitudes encore prudentes.

### Brique 6 — Validation croisée (`LeaveOneGroupOut`), régularisation et métriques
* **Concept :**
  * **Validation croisée par groupe (`LeaveOneGroupOut`)** : on cache un duel entier (aller + retour) pendant l'entraînement, puis on demande au modèle de le deviner. On répète l'opération sur **16 groupes** (**36 lignes binaires**).
  * **Régularisation (`C` / médiane `0.05`)** : un frein qui empêche le modèle de mémoriser par cœur un petit échantillon.
  * **Log-loss** : pénalise lourdement les prédictions trop sûres qui se trompent (plus c'est bas, mieux c'est).
  * **Brier score** : mesure la précision globale des probabilités (plus c'est bas, mieux c'est).
  * **Accuracy pondérée** : pourcentage de bons pronostics en tenant compte de la fiabilité de chaque duel.
  * **Dummy (`p = 0.5`)** : l'arbitre paresseux qui répond toujours « 50 / 50 ».
* **Ce que ça donne chez nous :**
  * Dummy (`p = 0.5`) : log-loss **`0.6931`**, Brier **`0.2500`**
  * Modèle (OOF) : log-loss **`0.7305`**, Brier **`0.2659`**, accuracy pondérée **`0.5641`**
* **Comment l'interpréter :** le modèle **bat le pile-ou-face en classement brut** (`0.5641` d'accuracy pondérée), mais **perd encore face au `50/50` prudent sur la qualité des probabilités** (`0.7305` vs `0.6931`). C'est le signe classique d'un petit échantillon où quelques duels atypiques coûtent cher en pénalité.

---

## 3. Bilan chiffré de la v1

| Indicateur | Valeur observée | Lecture directe |
| :--- | :--- | :--- |
| Personnages / Stats / Duels actifs | 30 / 30 / 22 | Base propre, 0 rejet au staging |
| Contrôles DQ-1 à DQ-4 | 0 / 0 / 0 / 0 | Cohérence structurelle validée |
| Matrice de features | 44 × 35 | Prête pour l'entraînement |
| Splits d'évaluation (`LeaveOneGroupOut`) | 16 (36 lignes binaires) | Évaluation stricte sans fuite |
| Régularisation médiane (`C`) | 0.05 | Forte prudence anti-surapprentissage |
| Accuracy pondérée (OOF) | **0.5641** | Légèrement au-dessus du hasard |
| Log-loss (OOF vs Dummy 0.5) | **0.7305** vs 0.6931 | Pénalité encore supérieure au neutre |
| Brier score (OOF vs Dummy 0.5) | **0.2659** vs 0.2500 | Calibration à consolider |
| Écart d'antisymétrie max | **2.22e-16** | Symétrie mathématique exacte |
| Snapshot de référence | `backups/_20261228_061619.sql` | État figé dans `artifacts/baseline_metrics.json` |

---

## 4. Ce que ça révèle (version fans de Marvel, zéro jargon)

Si on pose les équations et qu'on garde seulement l'histoire :

* **Natasha a un léger avantage sur le papier**, surtout quand le terrain joue pour elle :
  * **Embuscade urbaine (24h de repérage) :** **54,2 % pour Natasha** contre **45,8 % pour Okoye**.
  * **Dojo sans préparation :** **51,3 % pour Natasha** contre **48,7 % pour Okoye**.
* **Ce n'est pas un KO express :** des écarts de 51–54 % signifient un combat serré, où une erreur de placement, un gadget ou l'environnement font basculer la scène.
* **Le moteur du projet est déjà un vrai Jarvis de laboratoire :** il refuse les incohérences d'univers, il ne triche pas sur le sens du duel, et il garde une trace de chaque version.

---

## 5. Pourquoi les résultats ne sont pas encore au top (en langage humain)

Si l'arbitre hésite encore et se fait parfois reprendre par le `50/50`, ce n'est pas parce que le code est cassé :

1. **Il a trop peu de combats de référence :** juger des dizaines de nuances avec seulement une poignée de duels binaires, c'est comme demander à un arbitre débutant de noter un tournoi après avoir vu 18 matchs.
2. **Certains duels racontent des histoires contraires :** dans les films et comics, le scénario impose parfois des revanches, des retenues morales ou des contraintes qui bousculent la logique des stats brutes.
3. **Les notes de départ sont des estimations humaines :** transformer une impression de spectateur en chiffre sur `[0, 1]` comporte forcément une part de subjectivité.

**Comment arranger ça ?** Surtout par **la donnée**, pas par des bricolages de formule : ajouter davantage de duels clairs, séparer les combats « scénario/contrainte » des duels « à armes égales », et affiner les critères de contexte.

---

## 6. Rejoins l'arène : comment contribuer au meilleur classificateur possible

Tu n'as pas besoin de savoir coder pour faire progresser cet outil. En tant que fan de Marvel, voici comment tu peux aider :

* **Proposer des duels nets :** suggérer des affrontements où l'issue est bien documentée (dans un même univers), en précisant le cadre (corps-à-corps pur, terrain ouvert, infiltration).
* **Signaler les « pièges de scénario » :** repérer les combats où un héros retient ses coups, est blessé ou protégé par l'intrigue, afin qu'on les pondère avec lucidité.
* **Auditer les fiches de stats :** contester une note qui te semble injuste (ex. furtivité, mobilité, technologie) avec un exemple précis tiré d'un film, d'une série ou d'un run.
* **Partager tes idées d'architecture ou de règles :** proposer de nouveaux contextes (météo, espace clos, équipement interdit), des formats de tournois ou des façons de noter la confiance des sources.

**Tes idées sont les bienvenues :** dépose tes propositions (duels, remarques sur Okoye vs Natasha, nouveaux critères) — je les étudierai de mon côté pour décider lesquelles méritent d'entrer dans le prochain lot de données.