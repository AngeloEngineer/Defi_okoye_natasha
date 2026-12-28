import os
import pandas as pd
import psycopg

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://angelo_btma:02102004@localhost:5432/comparaison_nat_vs_okoye",
)

STAT_COLS = [
    "combat_skill_norm",
    "strength_norm",
    "speed_mobility_norm",
    "durability_norm",
    "stealth_norm",
    "tech_gadget_norm",
]


def build_feature_matrix(
    dsn: str = DSN,
    exclude_cross_universe: bool = True,
) -> pd.DataFrame:
    query = """
        WITH latest_stats AS (
            SELECT DISTINCT ON (character_id)
                stat_id,
                character_id,
                combat_skill_norm,
                strength_norm,
                speed_mobility_norm,
                durability_norm,
                stealth_norm,
                tech_gadget_norm,
                confidence AS stat_confidence
            FROM feats_or_stats
            ORDER BY character_id, confidence DESC, updated_at DESC
        ),
        enriched AS (
            SELECT
                v.matchup_id,
                v.fighter_1_id,
                v.fighter_2_id,
                v.context_id,
                v.universe_code,
                v.source_type,
                v.confidence,
                v.sample_weight,
                v.label_1_wins,
                v.is_swapped,
                (ca.universe_code <> cb.universe_code) AS is_cross_universe,
                c.environment_type,
                c.prep_time_hours,
                c.allow_stealth::int AS allow_stealth,
                c.allow_lethal_gear::int AS allow_lethal_gear,
                c.external_help_allowed::int AS external_help_allowed,
                s1.combat_skill_norm   AS f1_combat_skill,
                s1.strength_norm       AS f1_strength,
                s1.speed_mobility_norm AS f1_speed_mobility,
                s1.durability_norm     AS f1_durability,
                s1.stealth_norm        AS f1_stealth,
                s1.tech_gadget_norm    AS f1_tech_gadget,
                s2.combat_skill_norm   AS f2_combat_skill,
                s2.strength_norm       AS f2_strength,
                s2.speed_mobility_norm AS f2_speed_mobility,
                s2.durability_norm     AS f2_durability,
                s2.stealth_norm        AS f2_stealth,
                s2.tech_gadget_norm    AS f2_tech_gadget
            FROM v_matchups_antisymmetric v
            JOIN matchups m
              ON m.matchup_id = v.matchup_id
            JOIN characters ca
              ON ca.character_id = v.fighter_1_id
            JOIN characters cb
              ON cb.character_id = v.fighter_2_id
            JOIN contexts c
              ON c.context_id = v.context_id
            LEFT JOIN feats_or_stats s1_explicit
              ON s1_explicit.stat_id = CASE
                   WHEN NOT v.is_swapped THEN m.fighter_a_stat_id
                   ELSE m.fighter_b_stat_id
                 END
            LEFT JOIN latest_stats s1_fallback
              ON s1_fallback.character_id = v.fighter_1_id
            LEFT JOIN feats_or_stats s2_explicit
              ON s2_explicit.stat_id = CASE
                   WHEN NOT v.is_swapped THEN m.fighter_b_stat_id
                   ELSE m.fighter_a_stat_id
                 END
            LEFT JOIN latest_stats s2_fallback
              ON s2_fallback.character_id = v.fighter_2_id
            CROSS JOIN LATERAL (
                SELECT
                    COALESCE(s1_explicit.combat_skill_norm,   s1_fallback.combat_skill_norm)   AS combat_skill_norm,
                    COALESCE(s1_explicit.strength_norm,       s1_fallback.strength_norm)       AS strength_norm,
                    COALESCE(s1_explicit.speed_mobility_norm, s1_fallback.speed_mobility_norm) AS speed_mobility_norm,
                    COALESCE(s1_explicit.durability_norm,     s1_fallback.durability_norm)     AS durability_norm,
                    COALESCE(s1_explicit.stealth_norm,        s1_fallback.stealth_norm)        AS stealth_norm,
                    COALESCE(s1_explicit.tech_gadget_norm,    s1_fallback.tech_gadget_norm)    AS tech_gadget_norm
            ) s1
            CROSS JOIN LATERAL (
                SELECT
                    COALESCE(s2_explicit.combat_skill_norm,   s2_fallback.combat_skill_norm)   AS combat_skill_norm,
                    COALESCE(s2_explicit.strength_norm,       s2_fallback.strength_norm)       AS strength_norm,
                    COALESCE(s2_explicit.speed_mobility_norm, s2_fallback.speed_mobility_norm) AS speed_mobility_norm,
                    COALESCE(s2_explicit.durability_norm,     s2_fallback.durability_norm)     AS durability_norm,
                    COALESCE(s2_explicit.stealth_norm,        s2_fallback.stealth_norm)        AS stealth_norm,
                    COALESCE(s2_explicit.tech_gadget_norm,    s2_fallback.tech_gadget_norm)    AS tech_gadget_norm
            ) s2
        )
        SELECT *
        FROM enriched
        {where_clause}
        ORDER BY matchup_id, is_swapped;
    """
    where_clause = "WHERE NOT is_cross_universe" if exclude_cross_universe else ""

    sql = query.format(where_clause=where_clause)
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
            columns = [desc.name for desc in cur.description]

    df = pd.DataFrame.from_records(rows, columns=columns)
    if df.empty:
        raise ValueError(
            "La requête n'a retourné aucune ligne. Vérifie que les tables et "
            "v_matchups_antisymmetric sont bien peuplées."
        )

    # Calcul des features différentielles (x_1 - x_2)
    diff_map = {
        "combat_skill": "combat_skill_norm",
        "strength": "strength_norm",
        "speed_mobility": "speed_mobility_norm",
        "durability": "durability_norm",
        "stealth": "stealth_norm",
        "tech_gadget": "tech_gadget_norm",
    }
    for feat_name, _col_suffix in diff_map.items():
        col_1 = f"f1_{feat_name}"
        col_2 = f"f2_{feat_name}"
        df[f"diff_{feat_name}"] = df[col_1].astype(float) - df[col_2].astype(float)

    # Clé canonique de paire vectorisée pour éviter toute fuite au GroupKFold
    f1 = df["fighter_1_id"].astype(str)
    f2 = df["fighter_2_id"].astype(str)
    df["pair_group"] = f1.where(f1 <= f2, f2) + "__" + f2.where(f1 <= f2, f1)

    return df


if __name__ == "__main__":
    df_features = build_feature_matrix(exclude_cross_universe=True)
    print(f"Lignes : {len(df_features)} | Colonnes : {len(df_features.columns)}")
    cols_show = [
        "matchup_id",
        "is_swapped",
        "pair_group",
        "diff_combat_skill",
        "diff_stealth",
        "label_1_wins",
    ]
    print(df_features[cols_show].head(6).to_string(index=False))