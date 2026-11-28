"""Data for the Model tab's performance graphs: the deployed model's held-out predictions
(saved at training time), its size, and the adaptive retraining history."""
import json
from .config import MODEL, REPORTS
from .predict import load_bundle
from .evaluation_store import estimator_size, load_evaluation

_size = {'key': None, 'bytes': None}


def active_model_bytes(bundle):
    stat = MODEL.stat()
    key = (stat.st_mtime_ns, stat.st_size)
    if _size['key'] != key:
        _size.update(key=key, bytes=estimator_size(bundle['model']))
    return _size['bytes']


def performance():
    from .retrain_history import history   # imported here: retrain_history imports train
    bundle = load_bundle()
    report = bundle['report']
    evaluation, warning = load_evaluation(), None
    if evaluation is None:
        warning = 'No saved held-out predictions yet. Retrain the model once (python -m src.train) to record them.'
    elif evaluation.get('trained_at') != report.get('trained_at'):
        warning = 'Saved predictions belong to a different model version. Retrain to refresh them.'
        evaluation = None
    h = history()
    try:
        initial = json.loads((REPORTS/'initial_training.json').read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        initial = None
    return {'rows': evaluation['rows'] if evaluation else [], 'evaluation_kind': evaluation['kind'] if evaluation else None,
            'warning': warning, 'report': report, 'active_model_bytes': active_model_bytes(bundle),
            'initial': initial, 'updates': h['updates'], 'total_rows': h['total_rows'], 'complete_rows': h['complete_rows']}
