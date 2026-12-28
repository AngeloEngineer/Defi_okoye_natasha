import argparse
import csv
import os
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import psycopg

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://angelo_btma:02102004@localhost:5432/comparaison_nat_vs_okoye",
)

ALLOWED_UNIVERSES = {"MCU_199999", "COMICS_616", "WHAT_IF"}
ALLOWED_TIERS = {"street", "superhuman", "cosmic"}
ALLOWED_SOURCE_TYPES = {"mcu_canon", "comics_616", "what_if", "community_poll", "databook", "llm_extracted"}
ALLOWED_OUTCOMES = {Decimal("0.00"), Decimal("0.50"), Decimal("1.00")}


def _clean_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s != "" else None


def _parse_bool(val: Any, default: bool | None = None) -> bool | None:
    s = _clean_str(val)
    if s is None:
        return default
    low = s.lower()
    if low in {"true", "t", "1", "yes", "y"}:
        return True
    if low in {"false", "f", "0", "no", "n"}:
        return False
    raise ValueError(f"Booléen invalide : {val!r}")


def _parse_int(val: Any) -> int | None:
    s = _clean_str(val)
    if s is None:
        return None
    return int(Decimal(s))


def _parse_decimal(val: Any) -> Decimal | None:
    s = _clean_str(val)
    if s is None:
        return None
    try:
        return Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"Décimal invalide : {val!r}") from exc


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return [{k.strip(): v for k, v in row.items() if k is not None} for row in reader]


def load_characters_staging(cur: psycopg.Cursor, csv_path: Path, batch_id: str) -> int:
    rows = _read_csv_rows(csv_path)
    sql = """
        INSERT INTO stg_characters (
            batch_id, source_file, dq_status, dq_reason,
            character_id, name, alias, universe_code, faction,
            base_power_tier, height_cm, weight_kg, is_active_canon
        )
        VALUES (%s, %s, 'pending', NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    payload = []
    for r in rows:
        reasons = []
        try:
            is_canon = _parse_bool(r.get("is_active_canon"), default=True)
            height = _parse_int(r.get("height_cm"))
            weight = _parse_decimal(r.get("weight_kg"))
        except ValueError as e:
            is_canon, height, weight = None, None, None
            reasons.append(str(e))

        payload.append((
            batch_id,
            csv_path.name,
            _clean_str(r.get("character_id")),
            _clean_str(r.get("name")),
            _clean_str(r.get("alias")),
            _clean_str(r.get("universe_code")),
            _clean_str(r.get("faction")),
            _clean_str(r.get("base_power_tier")),
            height,
            weight,
            is_canon,
        ))

    if payload:
        cur.executemany(sql, payload)
    return len(payload)


def validate_characters_staging(cur: psycopg.Cursor, batch_id: str) -> tuple[int, int]:
    cur.execute(
        """
        SELECT ctid, character_id, name, universe_code, base_power_tier, height_cm, weight_kg
        FROM stg_characters
        WHERE batch_id = %s
        """,
        (batch_id,),
    )
    records = cur.fetchall()
    seen_ids: set[str] = set()
    updates: list[tuple[str, str | None, Any]] = []

    valid_cnt = 0
    rejected_cnt = 0

    for ctid, cid, name, univ, tier, height, weight in records:
        errors = []
        if not cid:
            errors.append("character_id manquant")
        elif cid in seen_ids:
            errors.append("doublon character_id dans le lot")
        else:
            seen_ids.add(cid)

        if not name:
            errors.append("name manquant")
        if univ not in ALLOWED_UNIVERSES:
            errors.append(f"universe_code invalide ({univ})")
        if tier not in ALLOWED_TIERS:
            errors.append(f"base_power_tier invalide ({tier})")
        if height is not None and height <= 0:
            errors.append("height_cm <= 0")
        if weight is not None and weight <= 0:
            errors.append("weight_kg <= 0")

        if errors:
            rejected_cnt += 1
            updates.append(("rejected", "; ".join(errors), ctid))
        else:
            valid_cnt += 1
            updates.append(("valid", None, ctid))

    cur.executemany(
        "UPDATE stg_characters SET dq_status = %s, dq_reason = %s WHERE ctid = %s",
        updates,
    )
    return valid_cnt, rejected_cnt


def promote_characters(cur: psycopg.Cursor, batch_id: str) -> int:
    cur.execute(
        """
        WITH dedup_valid AS (
            SELECT DISTINCT ON (character_id)
                character_id, name, alias, universe_code, faction,
                base_power_tier, height_cm, weight_kg,
                COALESCE(is_active_canon, TRUE) AS is_active_canon
            FROM stg_characters
            WHERE batch_id = %s AND dq_status = 'valid'
            ORDER BY character_id, loaded_at DESC
        )
        INSERT INTO characters (
            character_id, name, alias, universe_code, faction,
            base_power_tier, height_cm, weight_kg, is_active_canon
        )
        SELECT
            character_id, name, alias, universe_code, faction,
            base_power_tier, height_cm, weight_kg, is_active_canon
        FROM dedup_valid
        ON CONFLICT (character_id) DO UPDATE SET
            name            = EXCLUDED.name,
            alias           = EXCLUDED.alias,
            universe_code   = EXCLUDED.universe_code,
            faction         = EXCLUDED.faction,
            base_power_tier = EXCLUDED.base_power_tier,
            height_cm       = EXCLUDED.height_cm,
            weight_kg       = EXCLUDED.weight_kg,
            is_active_canon = EXCLUDED.is_active_canon
        """,
        (batch_id,),
    )
    return cur.rowcount


def load_stats_staging(cur: psycopg.Cursor, csv_path: Path, batch_id: str) -> int:
    rows = _read_csv_rows(csv_path)
    sql = """
        INSERT INTO stg_feats_or_stats (
            batch_id, source_file, dq_status, dq_reason,
            stat_id, character_id, state_label, source_type, source_ref,
            combat_skill_norm, strength_norm, speed_mobility_norm,
            durability_norm, stealth_norm, tech_gadget_norm,
            feat_summary, confidence
        )
        VALUES (%s, %s, 'pending', NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    payload = []
    for r in rows:
        payload.append((
            batch_id,
            csv_path.name,
            _clean_str(r.get("stat_id")),
            _clean_str(r.get("character_id")),
            _clean_str(r.get("state_label")),
            _clean_str(r.get("source_type")),
            _clean_str(r.get("source_ref")),
            _parse_decimal(r.get("combat_skill_norm")),
            _parse_decimal(r.get("strength_norm")),
            _parse_decimal(r.get("speed_mobility_norm")),
            _parse_decimal(r.get("durability_norm")),
            _parse_decimal(r.get("stealth_norm")),
            _parse_decimal(r.get("tech_gadget_norm")),
            _clean_str(r.get("feat_summary")),
            _parse_decimal(r.get("confidence")),
        ))
    if payload:
        cur.executemany(sql, payload)
    return len(payload)


def validate_stats_staging(cur: psycopg.Cursor, batch_id: str) -> tuple[int, int]:
    cur.execute(
        """
        SELECT
            s.ctid, s.stat_id, s.character_id, s.state_label, s.source_type, s.source_ref,
            s.combat_skill_norm, s.strength_norm, s.speed_mobility_norm,
            s.durability_norm, s.stealth_norm, s.tech_gadget_norm, s.confidence,
            (c.character_id IS NOT NULL) AS char_exists_prod
        FROM stg_feats_or_stats s
        LEFT JOIN characters c ON c.character_id = s.character_id
        WHERE s.batch_id = %s
        """,
        (batch_id,),
    )
    records = cur.fetchall()
    updates = []
    valid_cnt = rejected_cnt = 0

    for row in records:
        (
            ctid, stat_id, cid, state_label, src_type, src_ref,
            combat, strength, speed, durability, stealth, tech, conf, char_exists
        ) = row
        errors = []
        if not stat_id:
            errors.append("stat_id manquant")
        if not cid or not char_exists:
            errors.append("character_id absent de prod.characters")
        if not state_label:
            errors.append("state_label manquant")
        if src_type not in ALLOWED_SOURCE_TYPES:
            errors.append(f"source_type invalide ({src_type})")
        if not src_ref:
            errors.append("source_ref manquant")

        for col_name, val in [
            ("combat_skill_norm", combat),
            ("strength_norm", strength),
            ("speed_mobility_norm", speed),
            ("durability_norm", durability),
            ("stealth_norm", stealth),
            ("tech_gadget_norm", tech),
            ("confidence", conf),
        ]:
            if val is None or not (Decimal("0") <= val <= Decimal("1")):
                errors.append(f"{col_name} hors [0,1]")

        if errors:
            rejected_cnt += 1
            updates.append(("rejected", "; ".join(errors), ctid))
        else:
            valid_cnt += 1
            updates.append(("valid", None, ctid))

    cur.executemany(
        "UPDATE stg_feats_or_stats SET dq_status = %s, dq_reason = %s WHERE ctid = %s",
        updates,
    )
    return valid_cnt, rejected_cnt


def promote_stats(cur: psycopg.Cursor, batch_id: str) -> int:
    cur.execute(
        """
        WITH dedup_valid AS (
            SELECT DISTINCT ON (stat_id)
                stat_id, character_id, state_label, source_type, source_ref,
                combat_skill_norm, strength_norm, speed_mobility_norm,
                durability_norm, stealth_norm, tech_gadget_norm,
                feat_summary, confidence
            FROM stg_feats_or_stats
            WHERE batch_id = %s AND dq_status = 'valid'
            ORDER BY stat_id, loaded_at DESC
        )
        INSERT INTO feats_or_stats (
            stat_id, character_id, state_label, source_type, source_ref,
            combat_skill_norm, strength_norm, speed_mobility_norm,
            durability_norm, stealth_norm, tech_gadget_norm,
            feat_summary, confidence, updated_at
        )
        SELECT
            stat_id, character_id, state_label, source_type, source_ref,
            combat_skill_norm, strength_norm, speed_mobility_norm,
            durability_norm, stealth_norm, tech_gadget_norm,
            feat_summary, confidence, CURRENT_TIMESTAMP
        FROM dedup_valid
        ON CONFLICT (stat_id) DO UPDATE SET
            character_id        = EXCLUDED.character_id,
            state_label         = EXCLUDED.state_label,
            source_type         = EXCLUDED.source_type,
            source_ref          = EXCLUDED.source_ref,
            combat_skill_norm   = EXCLUDED.combat_skill_norm,
            strength_norm       = EXCLUDED.strength_norm,
            speed_mobility_norm = EXCLUDED.speed_mobility_norm,
            durability_norm     = EXCLUDED.durability_norm,
            stealth_norm        = EXCLUDED.stealth_norm,
            tech_gadget_norm    = EXCLUDED.tech_gadget_norm,
            feat_summary        = EXCLUDED.feat_summary,
            confidence          = EXCLUDED.confidence,
            updated_at          = CURRENT_TIMESTAMP
        """,
        (batch_id,),
    )
    return cur.rowcount


def load_matchups_staging(cur: psycopg.Cursor, csv_path: Path, batch_id: str) -> int:
    rows = _read_csv_rows(csv_path)
    sql = """
        INSERT INTO stg_matchups (
            batch_id, source_file, dq_status, dq_reason,
            matchup_id, fighter_a_id, fighter_b_id,
            fighter_a_stat_id, fighter_b_stat_id, context_id,
            universe_code, source_type, source_ref, outcome_a,
            is_plot_armored, confidence, sample_weight, notes
        )
        VALUES (%s, %s, 'pending', NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    payload = []
    for r in rows:
        payload.append((
            batch_id,
            csv_path.name,
            _clean_str(r.get("matchup_id")),
            _clean_str(r.get("fighter_a_id")),
            _clean_str(r.get("fighter_b_id")),
            _clean_str(r.get("fighter_a_stat_id")),
            _clean_str(r.get("fighter_b_stat_id")),
            _clean_str(r.get("context_id")),
            _clean_str(r.get("universe_code")),
            _clean_str(r.get("source_type")),
            _clean_str(r.get("source_ref")),
            _parse_decimal(r.get("outcome_a")),
            _parse_bool(r.get("is_plot_armored"), default=False),
            _parse_decimal(r.get("confidence")),
            _parse_decimal(r.get("sample_weight")),
            _clean_str(r.get("notes")),
        ))
    if payload:
        cur.executemany(sql, payload)
    return len(payload)


def validate_matchups_staging(cur: psycopg.Cursor, batch_id: str) -> tuple[int, int]:
    cur.execute(
        """
        SELECT
            m.ctid, m.matchup_id, m.fighter_a_id, m.fighter_b_id,
            m.fighter_a_stat_id, m.fighter_b_stat_id, m.context_id,
            m.universe_code, m.source_type, m.outcome_a, m.confidence, m.sample_weight,
            (ca.character_id IS NOT NULL) AS fa_ok,
            (cb.character_id IS NOT NULL) AS fb_ok,
            (ctx.context_id IS NOT NULL)  AS ctx_ok,
            (sa.stat_id IS NULL OR sa.character_id = m.fighter_a_id) AS sa_ok,
            (sb.stat_id IS NULL OR sb.character_id = m.fighter_b_id) AS sb_ok
        FROM stg_matchups m
        LEFT JOIN characters ca   ON ca.character_id = m.fighter_a_id
        LEFT JOIN characters cb   ON cb.character_id = m.fighter_b_id
        LEFT JOIN contexts ctx    ON ctx.context_id = m.context_id
        LEFT JOIN feats_or_stats sa ON sa.stat_id = m.fighter_a_stat_id
        LEFT JOIN feats_or_stats sb ON sb.stat_id = m.fighter_b_stat_id
        WHERE m.batch_id = %s
        """,
        (batch_id,),
    )
    records = cur.fetchall()
    updates = []
    valid_cnt = rejected_cnt = 0

    for row in records:
        (
            ctid, mid, fa, fb, sa_id, sb_id, ctx_id,
            univ, src_type, outcome, conf, weight,
            fa_ok, fb_ok, ctx_ok, sa_ok, sb_ok
        ) = row
        errors = []
        if not mid:
            errors.append("matchup_id manquant")
        if not fa or not fb or fa == fb:
            errors.append("combattants invalides ou identiques")
        if not fa_ok or not fb_ok:
            errors.append("combattant absent de prod.characters")
        if not ctx_ok:
            errors.append("context_id absent de prod.contexts")
        if not sa_ok or not sb_ok:
            errors.append("stat_id incompatible avec character_id")
        if univ not in ALLOWED_UNIVERSES:
            errors.append(f"universe_code invalide ({univ})")
        if src_type not in ALLOWED_SOURCE_TYPES:
            errors.append(f"source_type invalide ({src_type})")
        if outcome not in ALLOWED_OUTCOMES:
            errors.append(f"outcome_a invalide ({outcome})")
        if conf is None or not (Decimal("0") <= conf <= Decimal("1")):
            errors.append("confidence hors [0,1]")
        if weight is None or weight <= Decimal("0"):
            errors.append("sample_weight <= 0")

        if errors:
            rejected_cnt += 1
            updates.append(("rejected", "; ".join(errors), ctid))
        else:
            valid_cnt += 1
            updates.append(("valid", None, ctid))

    cur.executemany(
        "UPDATE stg_matchups SET dq_status = %s, dq_reason = %s WHERE ctid = %s",
        updates,
    )
    return valid_cnt, rejected_cnt


def promote_matchups(cur: psycopg.Cursor, batch_id: str) -> int:
    cur.execute(
        """
        WITH dedup_valid AS (
            SELECT DISTINCT ON (matchup_id)
                matchup_id, fighter_a_id, fighter_b_id,
                fighter_a_stat_id, fighter_b_stat_id, context_id,
                universe_code, source_type, source_ref, outcome_a,
                COALESCE(is_plot_armored, FALSE) AS is_plot_armored,
                confidence, sample_weight, notes
            FROM stg_matchups
            WHERE batch_id = %s AND dq_status = 'valid'
            ORDER BY matchup_id, loaded_at DESC
        )
        INSERT INTO matchups (
            matchup_id, fighter_a_id, fighter_b_id,
            fighter_a_stat_id, fighter_b_stat_id, context_id,
            universe_code, source_type, source_ref, outcome_a,
            is_plot_armored, confidence, sample_weight, notes
        )
        SELECT
            matchup_id, fighter_a_id, fighter_b_id,
            fighter_a_stat_id, fighter_b_stat_id, context_id,
            universe_code, source_type, source_ref, outcome_a,
            is_plot_armored, confidence, sample_weight, notes
        FROM dedup_valid
        ON CONFLICT (matchup_id) DO UPDATE SET
            fighter_a_id      = EXCLUDED.fighter_a_id,
            fighter_b_id      = EXCLUDED.fighter_b_id,
            fighter_a_stat_id = EXCLUDED.fighter_a_stat_id,
            fighter_b_stat_id = EXCLUDED.fighter_b_stat_id,
            context_id        = EXCLUDED.context_id,
            universe_code     = EXCLUDED.universe_code,
            source_type       = EXCLUDED.source_type,
            source_ref        = EXCLUDED.source_ref,
            outcome_a         = EXCLUDED.outcome_a,
            is_plot_armored   = EXCLUDED.is_plot_armored,
            confidence        = EXCLUDED.confidence,
            sample_weight     = EXCLUDED.sample_weight,
            notes             = EXCLUDED.notes
        """,
        (batch_id,),
    )
    return cur.rowcount


def run_promotion(entity: str, csv_path: Path, dsn: str = DSN, dry_run: bool = False) -> None:
    batch_id = f"{entity}_{uuid.uuid4().hex[:12]}"

    loaders = {
        "characters": (load_characters_staging, validate_characters_staging, promote_characters),
        "stats": (load_stats_staging, validate_stats_staging, promote_stats),
        "matchups": (load_matchups_staging, validate_matchups_staging, promote_matchups),
    }
    load_fn, validate_fn, promote_fn = loaders[entity]

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            loaded = load_fn(cur, csv_path, batch_id)
            valid_cnt, rejected_cnt = validate_fn(cur, batch_id)
            promoted = 0 if dry_run else promote_fn(cur, batch_id)
        if dry_run:
            conn.rollback()
        else:
            conn.commit()

    mode = "DRY-RUN" if dry_run else "COMMIT"
    print(
        f"[{mode}] batch={batch_id} entity={entity} loaded={loaded} "
        f"valid={valid_cnt} rejected={rejected_cnt} promoted={promoted}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Staging -> Validation -> UPSERT prod")
    parser.add_argument("--entity", required=True, choices=["characters", "stats", "matchups"])
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_promotion(entity=args.entity, csv_path=args.csv, dry_run=args.dry_run)


if __name__ == "__main__":
    main()