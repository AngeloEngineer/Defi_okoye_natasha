BEGIN;

INSERT INTO characters (
    character_id,
    name,
    alias,
    universe_code,
    faction,
    base_power_tier,
    height_cm,
    weight_kg,
    is_active_canon
)
VALUES
    ('mcu_steve_rogers',   'Steve Rogers',     'Captain America', 'MCU_199999', 'Avengers',             'superhuman', 188, 109.00, TRUE),
    ('mcu_bucky_barnes',   'Bucky Barnes',     'Winter Soldier',  'MCU_199999', 'Avengers',             'superhuman', 175, 118.00, TRUE),
    ('mcu_okoye',          'Okoye',            'Générale',        'MCU_199999', 'Wakanda / Dora Milaje', 'street',     178,  66.00, TRUE),
    ('mcu_t_challa',       'T''Challa',        'Black Panther',   'MCU_199999', 'Wakanda',              'superhuman', 183,  88.00, TRUE),
    ('mcu_natasha_romanoff','Natasha Romanoff','Black Widow',     'MCU_199999', 'Avengers',             'street',     163,  59.50, TRUE),
    ('comics_natasha_616', 'Natasha Romanova', 'Black Widow',     'COMICS_616', 'Avengers',             'street',     170,  60.00, TRUE)
ON CONFLICT (character_id) DO NOTHING;

INSERT INTO contexts (
    context_id,
    context_name,
    environment_type,
    prep_time_hours,
    allow_stealth,
    allow_lethal_gear,
    victory_condition,
    external_help_allowed
)
VALUES
    ('ctx_dojo_no_prep',    'Dojo sans préparation', 'close_quarters', 0.00,  FALSE, FALSE, 'incapacitation', FALSE),
    ('ctx_urban_stealth_24h','EmbUSCADE urbaine 24h','urban_night',   24.00, TRUE,  TRUE,  'objective',      FALSE),
    ('ctx_open_field',      'Champ ouvert',         'open_arena',     1.00,  FALSE, TRUE,  'ko',             FALSE)
ON CONFLICT (context_id) DO NOTHING;

INSERT INTO feats_or_stats (
    stat_id,
    character_id,
    state_label,
    source_type,
    source_ref,
    combat_skill_norm,
    strength_norm,
    speed_mobility_norm,
    durability_norm,
    stealth_norm,
    tech_gadget_norm,
    feat_summary,
    confidence,
    updated_at
)
VALUES
    ('st_steve_mcu',   'mcu_steve_rogers',    'standard',     'mcu_canon',  'Civil War',       0.920, 0.850, 0.820, 0.840, 0.780, 0.650, 'Seed smoke', 0.950, NOW()),
    ('st_bucky_mcu',   'mcu_bucky_barnes',    'standard',     'mcu_canon',  'Winter Soldier',  0.960, 0.860, 0.800, 0.820, 0.590, 0.720, 'Seed smoke', 0.950, NOW()),
    ('st_okoye_mcu',   'mcu_okoye',           'vibranium_spear','mcu_canon','Black Panther',   0.940, 0.620, 0.740, 0.660, 0.550, 0.800, 'Seed smoke', 0.920, NOW()),
    ('st_tchalla_mcu', 'mcu_t_challa',        'standard',     'mcu_canon',  'Black Panther',   0.910, 0.840, 0.860, 0.850, 0.730, 0.880, 'Seed smoke', 0.920, NOW()),
    ('st_natasha_mcu', 'mcu_natasha_romanoff','stealth_kit',  'mcu_canon',  'Avengers',        0.950, 0.550, 0.760, 0.580, 0.970, 0.820, 'Seed smoke', 0.900, NOW()),
    ('st_natasha_616', 'comics_natasha_616',  'standard',     'comics_616', 'Earth-616',       0.960, 0.580, 0.780, 0.620, 0.980, 0.850, 'Seed smoke', 0.700, NOW())
ON CONFLICT (stat_id) DO NOTHING;

INSERT INTO matchups (
    matchup_id,
    fighter_a_id,
    fighter_b_id,
    fighter_a_stat_id,
    fighter_b_stat_id,
    context_id,
    universe_code,
    source_type,
    source_ref,
    outcome_a,
    is_plot_armored,
    confidence,
    sample_weight,
    notes
)
VALUES
    ('m01', 'mcu_bucky_barnes',   'mcu_steve_rogers',   'st_bucky_mcu',   'st_steve_mcu',  'ctx_dojo_no_prep',     'MCU_199999', 'mcu_canon',      'Civil War',      1.00, FALSE, 0.950, 0.950, 'Seed smoke'),
    ('m02', 'mcu_okoye',          'mcu_t_challa',       'st_okoye_mcu',   'st_tchalla_mcu','ctx_open_field',       'MCU_199999', 'mcu_canon',      'Black Panther',  1.00, FALSE, 0.900, 0.900, 'Seed smoke'),
    ('m03', 'mcu_natasha_romanoff','mcu_okoye',         'st_natasha_mcu', 'st_okoye_mcu',  'ctx_urban_stealth_24h','MCU_199999', 'community_poll', 'Seed poll',      0.50, TRUE,  0.500, 0.250, 'Seed smoke'),
    ('m04', 'mcu_okoye',          'mcu_natasha_romanoff','st_okoye_mcu',  'st_natasha_mcu','ctx_dojo_no_prep',     'MCU_199999', 'mcu_canon',      'Seed canon',     0.50, TRUE,  0.800, 0.400, 'Seed smoke'),
    ('m05', 'comics_natasha_616', 'mcu_okoye',          'st_natasha_616', 'st_okoye_mcu',  'ctx_urban_stealth_24h','COMICS_616', 'comics_616',     'Cross-seed',     1.00, FALSE, 0.600, 0.350, 'Seed smoke')
ON CONFLICT (matchup_id) DO NOTHING;

COMMIT;