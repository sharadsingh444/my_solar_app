import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from .predict import recursive

def score(model, df, start, stop, rows=False):
    """Recursive 24-hour forecasts over [start, stop). With rows=True also return the hourly
    predictions that the metrics were computed from (timestamp, actual, predicted, radiation)."""
    actual, predicted, hourly = [], [], []
    for i in range(start, stop-23, 24):
        history = df.iloc[max(0,i-168):i]
        future = df.iloc[i:i+24]
        if future.consumption_kwh.isna().any():
            continue
        try:
            pred = recursive(model, history, future)
        except ValueError:
            continue
        actual.extend(future.consumption_kwh.tolist())
        predicted.extend(pred.consumption_kwh.tolist())
        if rows:
            hourly.extend({'timestamp': t.isoformat(), 'actual': float(a), 'predicted': float(p),
                           'radiation': None if r != r else float(r)}
                          for t, a, p, r in zip(future.timestamp, future.consumption_kwh, pred.consumption_kwh, future.radiation))
    if not actual:
        raise ValueError('No complete 24-hour evaluation windows. More clean historical data needed.')
    metrics = {'mae':float(mean_absolute_error(actual,predicted)), 'rmse':float(np.sqrt(mean_squared_error(actual,predicted))), 'r2':float(r2_score(actual,predicted)), 'hours':len(actual)}
    return (metrics, hourly) if rows else metrics

if __name__ == '__main__':
    from .config import REPORTS
    print((REPORTS/'metrics.json').read_text())
