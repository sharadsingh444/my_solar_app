"""Held-out evaluation predictions of the deployed model, saved at training time.

Graphs read these instead of recomputing: the deployed model is refitted on all data
(including the test hours), so re-predicting the test window with it would leak."""
import io
import json
import joblib
from .config import REPORTS

EVALUATION = REPORTS/'evaluation.json'


def estimator_size(model):
    """Serialized size of the estimator in bytes (0 for the previous-day baseline)."""
    if model is None:
        return 0
    buf = io.BytesIO()
    joblib.dump(model, buf, compress=0)
    return buf.tell()


def save_evaluation(kind, trained_at, model_name, rows):
    """kind: 'test' (initial training, held-out test set) or 'update' (adaptive comparison day)."""
    EVALUATION.write_text(json.dumps({'kind': kind, 'trained_at': trained_at, 'model': model_name, 'rows': rows}, allow_nan=False))


def load_evaluation():
    try:
        return json.loads(EVALUATION.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return None
