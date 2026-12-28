CREATE TABLE IF NOT EXISTS stg_characters (
    batch_id VARCHAR(64) NOT NULL,
    source_file VARCHAR(255) NOT NULL,
    loaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dq_status VARCHAR(16) NOT NULL DEFAULT 'pending', -- pending | valid | rejected
    dq_reason TEXT,
    character_id VARCHAR(64),
    name VARCHAR(120),
    alias VARCHAR(120),
    universe_code VARCHAR(32),
    faction VARCHAR(80),
    base_power_tier VARCHAR(32),
    height_cm SMALLINT,
    weight_kg NUMERIC(6, 2),
    is_active_canon BOOLEAN
);

CREATE TABLE IF NOT EXISTS stg_feats_or_stats (
    batch_id VARCHAR(64) NOT NULL,
    source_file VARCHAR(255) NOT NULL,
    loaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dq_status VARCHAR(16) NOT NULL DEFAULT 'pending',
    dq_reason TEXT,
    stat_id VARCHAR(64),
    character_id VARCHAR(64),
    state_label VARCHAR(80),
    source_type VARCHAR(32),
    source_ref VARCHAR(255),
    combat_skill_norm NUMERIC(4, 3),
    strength_norm NUMERIC(4, 3),
    speed_mobility_norm NUMERIC(4, 3),
    durability_norm NUMERIC(4, 3),
    stealth_norm NUMERIC(4, 3),
    tech_gadget_norm NUMERIC(4, 3),
    feat_summary TEXT,
    confidence NUMERIC(4, 3)
);

CREATE TABLE IF NOT EXISTS stg_matchups (
    batch_id VARCHAR(64) NOT NULL,
    source_file VARCHAR(255) NOT NULL,
    loaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    dq_status VARCHAR(16) NOT NULL DEFAULT 'pending',
    dq_reason TEXT,
    matchup_id VARCHAR(64),
    fighter_a_id VARCHAR(64),
    fighter_b_id VARCHAR(64),
    fighter_a_stat_id VARCHAR(64),
    fighter_b_stat_id VARCHAR(64),
    context_id VARCHAR(64),
    universe_code VARCHAR(32),
    source_type VARCHAR(32),
    source_ref VARCHAR(255),
    outcome_a NUMERIC(3, 2),
    is_plot_armored BOOLEAN,
    confidence NUMERIC(4, 3),
    sample_weight NUMERIC(5,3),
    notes TEXT
);