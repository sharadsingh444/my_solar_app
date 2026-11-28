import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from conftest import synthetic_hours
from src.config import MODEL
from src.database import store, load
from src.etl import electricity_hourly, weather_hourly
from src.train import train
from src import etl


def test_electricity_end_labels_become_hourly_interval_start(monkeypatch):
    monkeypatch.setitem(etl.CFG, 'electricity_interval_minutes', 15)
    monkeypatch.setitem(etl.CFG, 'electricity_timestamp_label', 'end')
    stamps = pd.date_range('2021-01-01 00:15', periods=8, freq='15min')
    raw = pd.DataFrame({'x_Timestamp': stamps.astype(str), 't_kWh': [.1]*7 + [None]})
    s = electricity_hourly(raw)
    assert str(s.index[0]) == '2021-01-01 00:00:00+05:30'
    assert s.iloc[0] == pytest.approx(.4)
    assert pd.isna(s.iloc[1])  # an incomplete hour stays missing, never zero


def test_weather_end_labelled_radiation_shifts_to_interval_start():
    raw = pd.DataFrame({'date_ist': ['2021-01-01 01:00', '2021-01-01 02:00', '2021-01-01 03:00'],
                        'temperature_2m': [10, 11, 12], 'relative_humidity_2m': [50, 50, 50],
                        'shortwave_radiation': [0, 100, 200]})
    w = weather_hourly(raw)
    # Radiation labelled 02:00 is the 01:00-02:00 mean, so it belongs to the 01:00 slot.
    assert w.loc['2021-01-01 01:00:00+05:30', 'radiation'] == 100


def test_initial_training_deploys_model_fitted_through_data_end(fresh_store):
    store(synthetic_hours(hours=24*30))
    report = train()
    bundle = joblib.load(MODEL)
    assert bundle['data_end'] == load().timestamp.max()
    assert report['test']['hours'] > 0


def test_retrain_needs_new_data_then_uses_it(fresh_store):
    df = synthetic_hours(hours=24*34)
    store(df.iloc[:24*30])
    train()
    with pytest.raises(ValueError, match='48 new hourly slots'):
        train(update=True)
    store(df.iloc[24*30:])
    report = train(update=True)
    bundle = joblib.load(MODEL)
    assert report['new_training_rows'] > 0
    assert report['old']['hours'] == report['candidate']['hours'] == 24
    if report['accepted']:
        # Accepted model is refitted on everything, including the held-out comparison day.
        assert bundle['data_end'] == df.timestamp.iloc[-1]
        assert bundle['name'] == report['selected']


def test_api_predict_and_bill(fresh_store):
    import main
    store(synthetic_hours(hours=24*30))
    train()
    client = TestClient(main.app)
    assert client.get('/health').json()['model_ready'] is True
    start = load().timestamp.iloc[-48].isoformat()
    r = client.post('/predict', json={'start': start, 'forecast_hours': 24, 'panel_capacity_kw': 3})
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body['hourly']) == 24
    assert body['totals']['grid_kwh'] <= body['totals']['consumption_kwh'] + 1e-9
    assert client.post('/predict', json={'start': start, 'mode': 'tomorrow'}).status_code == 422
    assert client.post('/bill', json={'consumption_kwh': 100, 'grid_kwh': 150}).status_code == 400
    urban = client.post('/bill', json={'consumption_kwh': 200, 'grid_kwh': 120, 'tariff_category': 'urban', 'contracted_load_kw': 3}).json()
    rural = client.post('/bill', json={'consumption_kwh': 200, 'grid_kwh': 120, 'tariff_category': 'rural', 'contracted_load_kw': 3}).json()
    assert urban['without_solar'] > rural['without_solar'] and urban['fixed_monthly'] == 330
    assert client.post('/bill', json={'consumption_kwh': 200, 'grid_kwh': 120, 'contracted_load_kw': 50}).status_code == 400
    assert {c['id'] for c in client.get('/tariffs').json()['categories']} == {'urban', 'rural'}


def test_api_live_mode_with_stale_data_uses_labelled_stand_in_week(fresh_store, monkeypatch):
    import main
    store(synthetic_hours(hours=24*30))
    train()
    seen = {}
    def fake_forecast(start, hours):
        seen['start'] = start
        t = pd.date_range(start, periods=hours, freq='h')
        return pd.DataFrame({'timestamp': t, 'temperature': 20.0, 'humidity': 50.0, 'cloud': 10.0,
                             'radiation': [max(0.0, 800*np.sin(np.pi*(h-6)/12)) for h in t.hour]})
    monkeypatch.setattr(main, 'forecast', fake_forecast)
    r = TestClient(main.app).post('/predict', json={'mode': 'live', 'forecast_hours': 24})
    assert r.status_code == 200, r.text
    body = r.json()
    now = pd.Timestamp.now(tz='Asia/Kolkata')
    assert seen['start'] == now.floor('h').normalize() + pd.Timedelta(days=1)   # tomorrow 00:00 IST
    assert body['history_source']['kind'] == 'stand_in' and body['weather_source'] == 'Open-Meteo forecast'
    assert pd.Timestamp(body['history_source']['to']).dayofweek == (seen['start'] - pd.Timedelta(hours=1)).dayofweek
    assert len(body['hourly']) == 24 and body['totals']['solar_kwh'] > 0


def test_stand_in_history_is_168_consecutive_hours_before_start():
    from src.stand_in import stand_in_history
    df = synthetic_hours(hours=24*20)
    start = pd.Timestamp('2026-11-29 00:00', tz='Asia/Kolkata')
    hist, source = stand_in_history(df, start)
    assert len(hist) == 168 and hist.timestamp.iloc[-1] == start - pd.Timedelta(hours=1)
    assert hist.timestamp.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all()
    assert pd.Timestamp(source['to']).dayofweek == (start - pd.Timedelta(hours=1)).dayofweek
    assert pd.Timestamp(source['to']).hour == 23


def test_performance_graph_data_matches_saved_metrics(fresh_store):
    """Graph rows are the exact held-out predictions the saved metrics were computed from."""
    import main
    from sklearn.metrics import mean_absolute_error
    df = synthetic_hours(hours=24*34)
    store(df.iloc[:24*30])
    client = TestClient(main.app)
    assert client.get('/model/performance').status_code == 404       # no model yet
    report = train()
    perf = client.get('/model/performance').json()
    rows = perf['rows']
    assert perf['warning'] is None and perf['evaluation_kind'] == 'test'
    assert len(rows) == report['test']['hours']
    assert mean_absolute_error([r['actual'] for r in rows], [r['predicted'] for r in rows]) == pytest.approx(report['test']['mae'])
    assert perf['active_model_bytes'] > 0 and perf['report']['model_bytes'] == pytest.approx(perf['active_model_bytes'], rel=0.1)
    # Adaptive update: comparison day is logged with previous and candidate predictions.
    store(df.iloc[24*30:])
    update = client.post('/retrain').json()
    perf = client.get('/model/performance').json()
    assert perf['updates'][-1]['trained_at'] == update['trained_at'] and perf['updates'][-1]['model_bytes'] > 0
    if update['accepted']:
        assert perf['evaluation_kind'] == 'update' and len(perf['rows']) == 24
        assert mean_absolute_error([r['actual'] for r in perf['rows']], [r['previous'] for r in perf['rows']]) == pytest.approx(update['old']['mae'])
    else:
        assert perf['evaluation_kind'] == 'test'   # rejected candidate: deployed model unchanged
