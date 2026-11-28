import json
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
# Optional overrides (tests, isolated experiments); defaults match the project layout.
DB = Path(os.environ.get("HOMESOLAR_DB", ROOT.parent / "database" / "homesolar.db"))
PROCESSED = ROOT / "data/processed"
MODEL = Path(os.environ.get("HOMESOLAR_MODEL", ROOT / "models/consumption_model.joblib"))
REPORTS = Path(os.environ.get("HOMESOLAR_REPORTS", ROOT / "reports"))
for folder in [DB.parent, PROCESSED, MODEL.parent, REPORTS]:
    folder.mkdir(parents=True, exist_ok=True)
