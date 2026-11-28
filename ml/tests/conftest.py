"""Point the database, model and reports at a temporary folder before src is imported."""
import os
import sqlite3
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

TMP = Path(tempfile.mkdtemp(prefix='homesolar-test-'))
os.environ['HOMESOLAR_DB'] = str(TMP/'test.db')
os.environ['HOMESOLAR_MODEL'] = str(TMP/'models'/'model.joblib')
os.environ['HOMESOLAR_REPORTS'] = str(TMP/'reports')


def synthetic_hours(start='2021-01-01', hours=24*40, seed=0):
    """Hourly interval-start readings with a daily consumption pattern driven by temperature."""
    rng = np.random.default_rng(seed)
    t = pd.date_range(start, periods=hours, freq='h', tz='Asia/Kolkata')
    h = t.hour.to_numpy()
    temperature = 22 + 6*np.sin(2*np.pi*(h-9)/24) + rng.normal(0, 1, hours)
    consumption = 0.1 + 0.08*np.exp(-((h-20)/2.5)**2) + 0.005*np.clip(temperature-24, 0, None) + rng.normal(0, .01, hours)
    return pd.DataFrame({'timestamp': t, 'consumption_kwh': consumption.clip(0),
                         'temperature': temperature, 'humidity': 55.0, 'cloud': np.nan,
                         'radiation': np.clip(850*np.sin(np.pi*(h+.5-6)/12), 0, None)})


@pytest.fixture
def fresh_store():
    """Empty database and no deployed model."""
    from src.config import DB, MODEL
    from src.evaluation_store import EVALUATION
    MODEL.unlink(missing_ok=True)
    EVALUATION.unlink(missing_ok=True)
    with sqlite3.connect(DB) as con:
        con.execute('DROP TABLE IF EXISTS readings')
        con.execute('DROP TABLE IF EXISTS retraining_history')
    yield
