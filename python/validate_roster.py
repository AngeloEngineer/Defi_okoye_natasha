from pathlib import Path
import pandas as pd

ROSTER_PATH = Path("data/raw/roster_target.csv")
ALLOWED_UNIVERSES = {"MCU_199999", "COMICS_616", "WHAT_IF"}
ALLOWED_TIERS = {"street", "superhuman", "cosmic"}
REQUIRED_COLS = {
    "character_id",
    "name",
    "universe_code",
    "base_power_tier",
    "height_cm",
    "weight_kg",
    "is_active_canon",
    "source_ref",
}

def validate_roster(path: Path = ROSTER_PATH) -> pd.DataFrame:
    df = pd.read_csv(path)

    missing = REQUIRED_COLS - set(df.columns)
    assert not missing, f"colonnes manquantes : {sorted(missing)}"

    assert df["character_id"].is_unique, "Doublons détectés sur character_id"
    dup_pairs = df.duplicated(subset=["name", "universe_code"], keep=False)
    assert not dup_pairs.any(), "Doublons (name, universe_code) détectés"

    bad_univ = set(df["universe_code"].dropna()) - ALLOWED_UNIVERSES
    assert not bad_univ, f"Univers non autorisés: {bad_univ}"

    bad_tier = set(df["base_power_tier"].dropna()) - ALLOWED_TIERS
    assert not bad_tier, f"Power tiers non autorisés: {bad_tier}"

    assert (df["height_cm"] > 0).all(), "height_cm doit être > 0"
    assert (df["weight_kg"] > 0).all(), "weight_kg doit être > 0"
    assert df["source_ref"].notna().all(), "source_ref obligatoire"

    print(f"Roster valide: {len(df)} personnages prêts pour le staging.")
    return df

if __name__ == "__main__":
    validate_roster()