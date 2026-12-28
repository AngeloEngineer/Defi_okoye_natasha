# Défi Okoye vs Natasha — Pipeline Data & Modèle Antisymétrique

Modèle reproductible de prédiction d'issue de duels dans l'univers Marvel (MCU / Earth-616), construit autour d'un pipeline PostgreSQL 16 + Python 3.12 dockerisé, de contrôles qualité (DQ gates), d'une promotion idempotente `staging -> prod` et d'une régression logistique antisymétrique évaluée par validation croisée groupée.

## Contextualisation

Le projet estime l'issue d'un duel (ici **Okoye vs Natasha Romanoff**) à partir d'écarts de statistiques normalisées et d'un contexte de combat, tout en garantissant une symétrie stricte :

$$P(A \text{ bat } B) + P(B \text{ bat } A) = 1$$

* **État actuel de la v1**
  * Base active : 30 personnages, 30 fiches de statistiques, 22 duels (après purge des lignes de test `m01`–`m05`)
  * Contrôles qualité : `0` décalage d'univers (`DQ-1`), `0` doublon (`DQ-2`), `0` incohérence `stat_id` ↔ `character_id` (`DQ-3`), `0` rupture de symétrie (`DQ-4`)
  * Matrice de features : 44 lignes × 35 colonnes (36 lignes binaires évaluées en `LeaveOneGroupOut` sur 16 groupes)
  * Évaluation OOF (`artifacts/baseline_metrics.json`) : accuracy pondérée `0.5641`, log-loss `0.7305` (vs `0.6931` pour `p=0.5`), Brier `0.2659` (vs `0.2500`), antisymétrie max `2.22e-16`
  * Snapshot de référence : `backups/_20261228_061619.sql` (conservé hors Git via `.gitignore`, attachable en release GitHub)

Pour la vulgarisation grand public et l'explication des concepts Data/IA, voir [documentation.md](documentation.md).

## Architecture du dépôt

* **Automatisation et conteneurs**
  * `Makefile` : cibles `up`, `down`, `ps`, `logs`, `init-db`, `seed`, `dq`, `features`, `train`, `pipeline`, `backup`, `restore`
  * `docker-compose.yml` : services `db` (PostgreSQL 16) et `app` (Python 3.12) avec volumes persistants
* **Base de données**
  * `sql/staging/01_stg_tables.sql` : tables de transit (`stg_characters`, `stg_feats_or_stats`, `stg_matchups`) recréées à vide au démarrage
  * `backups/` : dumps SQL horodatés locaux (`backups/*.sql` ignorés par Git, `backups/.gitkeep` conservé)
* **Données brutes (source de vérité versionnée)**
  * `data/raw/roster_target.csv` : référentiel des personnages
  * `data/raw/stats_target.csv` : statistiques normalisées et sources
  * `data/raw/matchups_target.csv` : duels, contextes, issues et pondérations
* **Pipelines Python**
  * `python/promote_staging_pg.py` : chargement CSV → validation → `UPSERT` idempotent vers `prod` (supporte `--dry-run`)
  * `python/dq_gates_pg.py` : gates `DQ-1` à `DQ-5`
  * `python/build_features_pg.py` : construction de la matrice différentielle symétrisée
  * `python/train_baseline_pg.py` : entraînement antisymétrique (`StandardScaler(with_mean=False)`), validation groupée et export JSON
* **Sorties**
  * `artifacts/baseline_metrics.json` : métriques OOF, coefficients standardisés et pronostics Okoye vs Natasha

## Reproductibilité (de zéro après `git clone`)

`data/staging/` est ignoré par Git car ce n'est qu'un sas local : la reproduction repart toujours de `sql/staging/01_stg_tables.sql` et des CSV de `data/raw/`.

```bash
# 1. Cloner et préparer la configuration locale
git clone [https://github.com/](https://github.com/)<TON_USER>/Defi_okoye_natasha.git
cd Defi_okoye_natasha
cp .env.example .env   # si le fichier existe, puis vérifier les variables DB_*

# 2. Démarrer PostgreSQL et l'environnement Python
make up
make ps

# 3. Initialiser le staging et injecter/promouvoir les données depuis data/raw/
make seed

# 4. Vérifier les DQ gates, construire les features, entraîner et sauvegarder
make pipeline
make backup

```

### Vérifications utiles / restauration

```bash
# Dry-run avant promotion d'un lot modifié
docker compose exec app python python/promote_staging_pg.py --entity matchups --csv data/raw/matchups_target.csv --dry-run

# Restaurer un snapshot SQL local
make restore FILE=backups/_20261228_061619.sql
make pipeline

```

## Guide de contribution

* **Ajouter des personnages ou statistiques**
* Compléter `roster_target.csv` puis `stats_target.csv` en respectant les bornes `[0, 1]` et en renseignant `source_ref`
* Valider avec `--dry-run` avant promotion


* **Ajouter des duels**
* Privilégier des affrontements intra-univers (`MCU_199999` ou `COMICS_616`) avec un `context_id` existant dans `prod.contexts`
* Documenter explicitement `is_plot_armored` et `source_type` pour ne pas biaiser les poids


* **Modifier le code ou les règles DQ**
* Préserver l'antisymétrie exacte : pas d'intercept (`fit_intercept=False`), pas de centrage (`with_mean=False`), et aucune fuite de `pair_group` entre train et validation
* Vérifier `make seed && make pipeline` et joindre l'extrait de `artifacts/baseline_metrics.json` à la PR



```