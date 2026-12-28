import os
import psycopg

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://angelo_btma:02102004@localhost:5432/comparaison_nat_vs_okoye",
)


def run_dq_gates(dsn: str = DSN) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            # 1. Cohérence d'univers entre matchups et characters
            cur.execute("""
                SELECT
                    m.matchup_id,
                    m.universe_code AS matchup_univ,
                    ca.universe_code AS fighter_a_univ,
                    cb.universe_code AS fighter_b_univ
                FROM matchups m
                JOIN characters ca ON ca.character_id = m.fighter_a_id
                JOIN characters cb ON cb.character_id = m.fighter_b_id
                WHERE m.universe_code <> ca.universe_code
                   OR m.universe_code <> cb.universe_code
            """)
            universe_mismatches = cur.fetchall()
            print(f"[DQ-1] Décalages d'univers détectés : {len(universe_mismatches)}")
            for row in universe_mismatches:
                print("  ->", row)

            # 2. Doublons ou paires contradictoires sur le même contexte et univers
            cur.execute("""
                SELECT
                    LEAST(fighter_a_id, fighter_b_id) AS f_min,
                    GREATEST(fighter_a_id, fighter_b_id) AS f_max,
                    context_id,
                    universe_code,
                    COUNT(*) AS nb_matchups,
                    COUNT(DISTINCT source_type) AS nb_sources
                FROM matchups
                GROUP BY 1, 2, 3, 4
                HAVING COUNT(*) > 1
            """)
            duplicates = cur.fetchall()
            print(f"[DQ-2] Paires dupliquées (même contexte/univers) : {len(duplicates)}")
            for row in duplicates:
                print("  ->", row)

            # 3. Cohérence des stat_id liés aux combattants
            cur.execute("""
                SELECT
                    m.matchup_id,
                    sa.character_id AS stat_a_char,
                    m.fighter_a_id,
                    sb.character_id AS stat_b_char,
                    m.fighter_b_id
                FROM matchups m
                LEFT JOIN feats_or_stats sa ON sa.stat_id = m.fighter_a_stat_id
                LEFT JOIN feats_or_stats sb ON sb.stat_id = m.fighter_b_stat_id
                WHERE (sa.character_id IS NOT NULL AND sa.character_id <> m.fighter_a_id)
                   OR (sb.character_id IS NOT NULL AND sb.character_id <> m.fighter_b_id)
            """)
            stat_mismatches = cur.fetchall()
            print(f"[DQ-3] Incohérences stat_id <-> character_id : {len(stat_mismatches)}")
            for row in stat_mismatches:
                print("  ->", row)

            # 4. Symétrie de la vue antisymétrique
            cur.execute("""
                SELECT matchup_id, COUNT(*) AS n, SUM(label_1_wins) AS s
                FROM v_matchups_antisymmetric
                GROUP BY matchup_id
                HAVING COUNT(*) <> 2 OR ABS(SUM(label_1_wins) - 1.0) > 1e-6
            """)
            sym_errors = cur.fetchall()
            print(f"[DQ-4] Ruptures de symétrie dans la vue : {len(sym_errors)}")
            for row in sym_errors:
                print("  ->", row)

            # 5. Audit des sample_weight (formule déterministe)
            cur.execute("""
                WITH base_weights AS (
                    SELECT
                        m.matchup_id,
                        m.source_type,
                        m.confidence,
                        m.is_plot_armored,
                        m.sample_weight,
                        CASE m.source_type
                            WHEN 'mcu_canon'      THEN 1.00
                            WHEN 'comics_616'     THEN 0.65
                            WHEN 'what_if'        THEN 0.50
                            WHEN 'community_poll' THEN 0.30
                            ELSE 0.25
                        END AS source_prior,
                        CASE WHEN m.is_plot_armored THEN 0.50 ELSE 1.00 END AS plot_factor,
                        CASE
                            WHEN m.universe_code <> ca.universe_code
                              OR m.universe_code <> cb.universe_code
                            THEN 0.25 ELSE 1.00
                        END AS univ_factor
                    FROM matchups m
                    JOIN characters ca ON ca.character_id = m.fighter_a_id
                    JOIN characters cb ON cb.character_id = m.fighter_b_id
                )
                SELECT
                    matchup_id,
                    source_type,
                    confidence,
                    is_plot_armored,
                    sample_weight AS current_weight,
                    ROUND(
                        GREATEST(
                            0.05::numeric,
                            (source_prior * confidence * plot_factor * univ_factor)::numeric
                        ),
                        3
                    ) AS proposed_weight
                FROM base_weights
                ORDER BY matchup_id
            """)
            weights_preview = cur.fetchall()
            print("\n[DQ-5] Comparatif sample_weight actuel vs proposé :")
            for row in weights_preview:
                print("  ->", row)


if __name__ == "__main__":
    run_dq_gates()