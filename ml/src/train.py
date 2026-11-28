import json
from datetime import datetime, timezone
import joblib
from sklearn.base import clone
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from .config import MODEL, REPORTS
from .database import load
from .features import FEATURES, make_features
from .evaluate import score
from .evaluation_store import estimator_size, save_evaluation


def candidates():
    return {'previous_day': None,
            'linear': LinearRegression(),
            'random_forest': RandomForestRegressor(n_estimators=100, min_samples_leaf=3, random_state=42, n_jobs=-1),
            'gradient_boosting': HistGradientBoostingRegressor(max_iter=100, random_state=42)}


def training_rows(df):
    """Complete feature rows built only from the rows passed in (no look-ahead)."""
    return make_features(df).dropna(subset=FEATURES+['consumption_kwh'])


def fit(estimator, df):
    """Fresh copy of estimator fitted on df; None (previous-day baseline) stays None."""
    if estimator is None:
        return None
    x = training_rows(df)
    if len(x) < 24:
        raise ValueError('Too few complete training feature rows.')
    return clone(estimator).fit(x[FEATURES], x.consumption_kwh)


def save(model, name, df, report):
    """Persist a deployed model. data_end is the last hour the deployed model was fitted on."""
    bundle = {'model': model, 'name': name, 'features': FEATURES, 'data_end': df.timestamp.iloc[-1], 'report': report}
    temp = MODEL.with_suffix('.tmp')
    joblib.dump(bundle, temp)
    temp.replace(MODEL)
    (REPORTS/'metrics.json').write_text(json.dumps(report, indent=2))


def train(update=False):
    df = load().set_index('timestamp').asfreq('h').reset_index()
    n = len(df)
    if n < 336:
        raise ValueError('Need more hourly data (at least 336 hours, preferably several months).')
    if update and MODEL.exists():
        return update_existing(df)
    a, b = int(n*.70), int(n*.85)
    if len(training_rows(df.iloc[:a])) < 24:
        raise ValueError('Too few complete training feature rows.')
    models = candidates()
    metrics = {}
    for name, model in models.items():
        metrics[name] = score(fit(model, df.iloc[:a]), df, a, b)
        print(name, metrics[name])
    name = min(metrics, key=lambda k: metrics[k]['mae'])
    # Test: selected model refitted on train+validation, scored on unseen test hours.
    test, test_rows = score(fit(models[name], df.iloc[:b]), df, b, n, rows=True)
    # Deploy: refit on all stored hours so the deployed model has seen everything up to data_end.
    deployed = fit(models[name], df)
    report = {'selected': name, 'validation': metrics, 'test': test, 'accepted': True,
              'trained_at': datetime.now(timezone.utc).isoformat(),
              'training_rows': len(training_rows(df)), 'data_end': df.timestamp.iloc[-1].isoformat(),
              'model_bytes': estimator_size(deployed)}
    save(deployed, name, df, report)
    save_evaluation('test', report['trained_at'], name, test_rows)
    # Kept separately so the growth/size graphs still show the starting point after adaptive updates.
    (REPORTS/'initial_training.json').write_text(json.dumps(report, indent=2))
    (REPORTS/'last_training.json').write_text(json.dumps(report, indent=2))
    print(report)
    return report


def update_existing(df):
    old = joblib.load(MODEL)
    fresh = df.index[df.timestamp > old['data_end']]
    if len(fresh) < 48:
        raise ValueError('Need at least 48 new hourly slots: training plus independent evaluation.')
    first = int(fresh[0])
    # Keep the deployed model's family; a previous-day baseline is challenged by a random forest.
    name = old.get('name') if old['model'] is not None else 'random_forest'
    estimator = old['model'] if old['model'] is not None else candidates()['random_forest']
    # Reserve the last complete forecast day for a common comparison.
    for end in range(len(df), first + 24, -1):
        start = end - 24
        if start <= first:
            continue
        x = training_rows(df.iloc[:start])
        new_rows = int((x.timestamp > old['data_end']).sum())
        if not new_rows or len(x) < 24:
            continue
        try:
            old_score, old_rows = score(old['model'], df, start, end, rows=True)
        except ValueError:
            continue
        candidate = fit(estimator, df.iloc[:start])
        new_score, cand_rows = score(candidate, df, start, end, rows=True)
        accepted = new_score['mae'] <= old_score['mae']
        report = {'selected': name, 'accepted': accepted, 'old': old_score, 'candidate': new_score, 'test': new_score,
                  'training_rows': len(x), 'new_training_rows': new_rows,
                  'evaluation_start': df.timestamp.iloc[start].isoformat(),
                  'trained_at': datetime.now(timezone.utc).isoformat(), 'data_end': df.timestamp.iloc[-1].isoformat(),
                  'model_bytes': estimator_size(candidate)}
        if accepted:
            # The evaluation day was held out only for the comparison; deploy a fit on all hours.
            deployed = fit(estimator, df)
            report['model_bytes'] = estimator_size(deployed)
            save(deployed, name, df, report)
            save_evaluation('update', report['trained_at'], name,
                            [{**n, 'previous': o['predicted']} for n, o in zip(cand_rows, old_rows)])
        (REPORTS/'last_training.json').write_text(json.dumps(report, indent=2))
        return report
    raise ValueError('No usable new training rows and independent complete 24-hour evaluation window.')


if __name__ == '__main__':
    train()
