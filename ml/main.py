from threading import Lock
from typing import Literal
import pandas as pd
import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from src.config import CFG, MODEL
from src.database import load, store
from src.predict import predict, load_bundle
from src.weather import forecast
from src.stand_in import stand_in_history
from src.solar import energy_balance
from src.bill import estimate_monthly
from src.tariffs import tariff_for, options as tariff_options
from src.update_model import COLUMNS
from src.etl import timestamps
from src.raw_upload import process_raw
from src.retrain_history import retrain_logged, history as retraining_history
from src.model_performance import performance

# Live mode accepts readings that lag the current hour by at most this many hours.
LIVE_MAX_LAG_HOURS = 3

app = FastAPI(title='Home-Solar ML API')
update_lock = Lock()

class Prediction(BaseModel):
    house_id: str = 'BR02'
    forecast_hours: int = Field(24,ge=1,le=168)
    panel_capacity_kw: float = Field(3,ge=0,le=100)
    performance_ratio: float = Field(.8,gt=0,le=1)
    mode: Literal['historical','live'] = 'historical'
    start: str | None = None

class Bill(BaseModel):
    consumption_kwh: float = Field(ge=0)
    grid_kwh: float = Field(ge=0)
    export_kwh: float = Field(0,ge=0)
    # Optional tariff selection; omit both to use the tariff in config.json.
    tariff_category: Literal['urban','rural'] | None = None
    contracted_load_kw: int | None = None

class Reading(BaseModel):
    timestamp: str
    consumption_kwh: float = Field(ge=0)
    temperature: float
    humidity: float = Field(ge=0,le=100)
    cloud: float | None = Field(None,ge=0,le=100)
    radiation: float = Field(ge=0)

@app.get('/health')
def health():
    return {'status':'running','model_ready':MODEL.exists(),'house_id':CFG['house_id']}

@app.get('/model/info')
def info():
    if not MODEL.exists():
        raise HTTPException(404,'Train model first.')
    return load_bundle()['report']

@app.get('/model/performance')
def model_performance():
    if not MODEL.exists():
        raise HTTPException(404,'Train model first.')
    with update_lock:
        return performance()

@app.post('/predict')
def prediction(req: Prediction):
    try:
        if req.house_id != CFG['house_id']:
            raise ValueError('Only BR02 is supported.')
        df = load()
        if df.empty:
            raise ValueError('Run ETL first.')
        if req.mode == 'historical':
            if not req.start:
                raise ValueError('Specify historical start timestamp.')
            start = timestamps(pd.Series([req.start])).iloc[0]
            future = df[df.timestamp >= start].head(req.forecast_hours).drop(columns='consumption_kwh')
            if len(future)!=req.forecast_hours or future.timestamp.iloc[0]!=start:
                raise ValueError('Historical weather window unavailable.')
        elif req.mode == 'live':
            start = df.timestamp.max()+pd.Timedelta(hours=1)
            now = pd.Timestamp.now(tz=CFG['timezone']).floor('h')
            history = None
            if not now-pd.Timedelta(hours=LIVE_MAX_LAG_HOURS) <= start <= now:
                # No recent readings: forecast from tomorrow 00:00 IST with the live weather forecast and a
                # clearly labelled stand-in usage week (see src/stand_in.py).
                start = now.normalize()+pd.Timedelta(days=1)
                history, source = stand_in_history(df, start)
            else:
                source = {'kind':'recent_readings','latest_stored_hour':df.timestamp.max().isoformat(),
                          'note':'Usage history: real readings up to the last completed hour.'}
            try:
                future = forecast(start,req.forecast_hours)
            except requests.RequestException as e:
                raise HTTPException(502,f'Weather forecast service unavailable: {e}') from e
        if req.mode == 'historical' or history is None:
            history = df[df.timestamp < start]
        result = energy_balance(predict(history,future),req.panel_capacity_kw,req.performance_ratio)
        cols = ['consumption_kwh','solar_kwh','grid_kwh','export_kwh','self_use_kwh']
        totals = result[cols].sum().round(4).to_dict()
        result.timestamp = result.timestamp.map(lambda t:t.isoformat())
        return {'house_id':req.house_id,'mode':req.mode,**({'weather_source':'Open-Meteo forecast','history_source':source} if req.mode=='live' else {}),'totals':totals,'hourly':result.round(5).astype(object).where(pd.notna(result), None).to_dict('records')}
    except (ValueError,FileNotFoundError) as e:
        raise HTTPException(400,str(e)) from e

@app.post('/bill')
def bill(req: Bill):
    if req.grid_kwh > req.consumption_kwh + 1e-9:
        raise HTTPException(400,'Grid import exceeds consumption.')
    try:
        tariff = None
        if req.tariff_category is not None or req.contracted_load_kw is not None:
            tariff = tariff_for(req.tariff_category or 'urban', req.contracted_load_kw or CFG['tariff'].get('contracted_load_kw',2))
        return estimate_monthly(req.consumption_kwh,min(req.grid_kwh,req.consumption_kwh),req.export_kwh,tariff)
    except ValueError as e:
        raise HTTPException(400,str(e)) from e

@app.get('/tariffs')
def tariffs():
    return {**tariff_options(),'default':{'name':CFG['tariff']['name'],'contracted_load_kw':CFG['tariff'].get('contracted_load_kw')}}

@app.post('/readings')
def readings(rows: list[Reading]):
    with update_lock:
        try:
            if not rows:
                raise ValueError('No readings provided.')
            df = pd.DataFrame([r.model_dump() for r in rows],columns=COLUMNS)
            df.timestamp = timestamps(df.timestamp)
            old = load()
            if df.timestamp.duplicated().any() or (df.timestamp != df.timestamp.dt.floor('h')).any() or (not old.empty and df.timestamp.min()<=old.timestamp.max()):
                raise ValueError('Readings must be unique hourly timestamps after existing data.')
            store(df)
            return {'added':len(df)}
        except ValueError as e:
            raise HTTPException(400,str(e)) from e

@app.post('/retrain')
def retrain():
    with update_lock:
        try:
            return retrain_logged()
        except ValueError as e:
            raise HTTPException(400,str(e)) from e


# Two-file raw upload; reuse the existing update lock.
class RawUploadRequest(BaseModel):
    electricity_csv: str
    weather_csv: str
    commit: bool = False

@app.post('/readings/raw')
def raw_readings(req: RawUploadRequest):
    with update_lock:
        try:
            return process_raw(req.electricity_csv, req.weather_csv, req.commit)
        except (ValueError, KeyError) as exc:
            raise HTTPException(400, str(exc)) from exc

@app.get("/model/history")
def model_history():
    with update_lock:
        return retraining_history()
