SHELL := /bin/bash
DB_SERVICE := db
APP_SERVICE := app
DB_NAME ?= marvel_matchups
DB_USER ?= postgres
BACKUP_DIR := backups

.PHONY: up down ps logs dq features train pipeline backup restore

up:
	docker compose up -d --build

down:
	docker compose down

ps:
	docker compose ps

logs:
	docker compose logs -f $(DB_SERVICE)

dq:
	docker compose exec $(APP_SERVICE) python python/dq_gates_pg.py

features:
	docker compose exec $(APP_SERVICE) python python/build_features_pg.py

train:
	docker compose exec $(APP_SERVICE) python python/train_baseline_pg.py

pipeline: dq features train

backup:
	@mkdir -p $(BACKUP_DIR)
	@ts=$$(date +%Y%m%d_%H%M%S); \
	docker compose exec -T $(DB_SERVICE) pg_dump -U $(DB_USER) -d $(DB_NAME) --clean --if-exists > "$(BACKUP_DIR)/$${DB_NAME}_$${ts}.sql"; \
	echo "Backup OK -> $(BACKUP_DIR)/$${DB_NAME}_$${ts}.sql"

restore:
	@test -n "$(FILE)" || (echo "Usage: make restore FILE=backups/xxx.sql" && exit 1)
	docker compose exec -T $(DB_SERVICE) psql -U $(DB_USER) -d $(DB_NAME) < "$(FILE)"

init-db:
	docker compose exec -T $(DB_SERVICE) psql -U $(DB_USER) -d $(DB_NAME) -f sql/staging/01_stg_tables.sql

seed: init-db
	docker compose exec $(APP_SERVICE) python python/promote_staging_pg.py --entity characters --csv data/raw/roster_target.csv
	docker compose exec $(APP_SERVICE) python python/promote_staging_pg.py --entity stats --csv data/raw/stats_target.csv
	docker compose exec $(APP_SERVICE) python python/promote_staging_pg.py --entity matchups --csv data/raw/matchups_target.csv