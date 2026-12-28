CREATE TABLE characters (
    character_id      VARCHAR(64) PRIMARY KEY, -- ex. 'mcu_okoye', 'mcu_natasha_romanoff'
    name              VARCHAR(120) NOT NULL,
    alias             VARCHAR(120),
    universe_code     VARCHAR(32)  NOT NULL, -- 'MCU_199999', 'COMICS_616', 'WHAT_IF'
    faction           VARCHAR(80),           -- 'Wakanda / Dora Milaje', 'Avengers'
    base_power_tier   VARCHAR(32)  NOT NULL, -- 'street', 'superhuman', 'cosmic'
    height_cm         SMALLINT     CHECK (height_cm > 0),
    weight_kg         NUMERIC(6,2) CHECK (weight_kg > 0),
    is_active_canon   BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE feats_or_stats (
    stat_id               VARCHAR(64)  PRIMARY KEY,
    character_id          VARCHAR(64)  NOT NULL REFERENCES characters(character_id),
    state_label           VARCHAR(80)  NOT NULL, -- 'standard', 'vibranium_spear', 'stealth_kit'
    source_type           VARCHAR(32)  NOT NULL, -- 'mcu_canon', 'databook', 'comics_616', 'llm_extracted'
    source_ref            VARCHAR(255) NOT NULL, -- titre, film, URL ou édition
    combat_skill_norm     NUMERIC(4,3) NOT NULL CHECK (combat_skill_norm BETWEEN 0 AND 1),
    strength_norm         NUMERIC(4,3) NOT NULL CHECK (strength_norm BETWEEN 0 AND 1),
    speed_mobility_norm   NUMERIC(4,3) NOT NULL CHECK (speed_mobility_norm BETWEEN 0 AND 1),
    durability_norm       NUMERIC(4,3) NOT NULL CHECK (durability_norm BETWEEN 0 AND 1),
    stealth_norm          NUMERIC(4,3) NOT NULL CHECK (stealth_norm BETWEEN 0 AND 1),
    tech_gadget_norm      NUMERIC(4,3) NOT NULL CHECK (tech_gadget_norm BETWEEN 0 AND 1),
    feat_summary          TEXT,
    confidence            NUMERIC(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    updated_at            TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE contexts (
    context_id            VARCHAR(64)  PRIMARY KEY,
    context_name          VARCHAR(100) NOT NULL UNIQUE,
    environment_type      VARCHAR(32)  NOT NULL, -- 'close_quarters', 'urban_night', 'open_arena', 'lab_tech'
    prep_time_hours       NUMERIC(6,2) NOT NULL DEFAULT 0 CHECK (prep_time_hours >= 0),
    allow_stealth         BOOLEAN      NOT NULL DEFAULT FALSE,
    allow_lethal_gear     BOOLEAN      NOT NULL DEFAULT TRUE,
    victory_condition     VARCHAR(32)  NOT NULL, -- 'ko', 'incapacitation', 'capture', 'objective'
    external_help_allowed BOOLEAN      NOT NULL DEFAULT FALSE
);

CREATE TABLE matchups (
    matchup_id        VARCHAR(64)  PRIMARY KEY,
    fighter_a_id      VARCHAR(64)  NOT NULL REFERENCES characters(character_id),
    fighter_b_id      VARCHAR(64)  NOT NULL REFERENCES characters(character_id),
    fighter_a_stat_id VARCHAR(64)  REFERENCES feats_or_stats(stat_id),
    fighter_b_stat_id VARCHAR(64)  REFERENCES feats_or_stats(stat_id),
    context_id        VARCHAR(64)  NOT NULL REFERENCES contexts(context_id),
    universe_code     VARCHAR(32)  NOT NULL,
    source_type       VARCHAR(32)  NOT NULL, -- 'mcu_canon', 'comics_616', 'what_if', 'community_poll'
    source_ref        VARCHAR(255),
    outcome_a         NUMERIC(3,2) NOT NULL CHECK (outcome_a IN (0.00, 0.50, 1.00)),
    is_plot_armored   BOOLEAN      NOT NULL DEFAULT FALSE,
    confidence        NUMERIC(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    sample_weight     NUMERIC(5,3) NOT NULL CHECK (sample_weight > 0),
    notes             TEXT,
    CHECK (fighter_a_id <> fighter_b_id)
);

CREATE VIEW v_matchups_antisymmetric AS
SELECT
    matchup_id,
    fighter_a_id AS fighter_1_id,
    fighter_b_id AS fighter_2_id,
    context_id,
    universe_code,
    source_type,
    confidence,
    sample_weight,
    outcome_a    AS label_1_wins,
    FALSE        AS is_swapped
FROM matchups
UNION ALL
SELECT
    matchup_id,
    fighter_b_id          AS fighter_1_id,
    fighter_a_id          AS fighter_2_id,
    context_id,
    universe_code,
    source_type,
    confidence,
    sample_weight,
    (1.00 - outcome_a)    AS label_1_wins,
    TRUE                  AS is_swapped
FROM matchups;