"""Adaptive replay step. Run only inside the isolated copy created by test_adaptive.py."""
import json
import joblib
from .config import MODEL, REPORTS
from .database import load
from .evaluate import score
from .train import candidates, fit, save, training_rows
from .evaluation_store import estimator_size, save_evaluation
from datetime import datetime, timezone


def replay(start):
    df = load().set_index('timestamp').asfreq('h').reset_index()
    old = joblib.load(MODEL)
    x = training_rows(df.iloc[:start])
    fresh = int((x.timestamp > old['data_end']).sum())
    if not fresh:
        raise ValueError('No usable new training rows.')
    name = old.get('name') if old['model'] is not None else 'random_forest'
    estimator = old['model'] if old['model'] is not None else candidates()['random_forest']
    candidate = fit(estimator, df.iloc[:start])
    previous, old_rows = score(old['model'], df, start, start+24, rows=True)
    updated, cand_rows = score(candidate, df, start, start+24, rows=True)
    accepted = updated['mae'] <= previous['mae']
    result = {'selected': name, 'new_training_rows': fresh, 'training_rows': len(x),
              'evaluation_start': df.timestamp.iloc[start].isoformat(),
              'old': previous, 'candidate': updated, 'accepted': accepted,
              'trained_at': datetime.now(timezone.utc).isoformat(), 'model_bytes': estimator_size(candidate)}
    if accepted:
        # Fitted through start-1 only, so data_end must be start-1, not the end of the database.
        save(candidate, name, df.iloc[:start], result)
        save_evaluation('update', result['trained_at'], name, [{**n, 'previous': o['predicted']} for n, o in zip(cand_rows, old_rows)])
    (REPORTS/'adaptive_replay.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
