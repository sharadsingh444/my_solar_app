# Home-Solar Python scripts — self-dev only

Copy the ml folder contents into your existing ml directory. Keep your notebooks and raw files. Run all commands from ml in PowerShell. This package does not include actual data, trained weights, Express, React, or verified UPPCL rates.

1. `python -m venv .venv` (skip if already created)
2. `.\.venv\Scripts\Activate.ps1`
3. `python -m pip install -r requirements.txt`
4. Put BR02 and M01 files in data/raw/electricity and data/raw/weather. Edit file names in config.json if necessary. CSV and XLSX supported.
5. `python -m src.inspect_data` — inspect column names and units. Configure all null column fields, interval lengths and timestamp labels in config.json. Confirm cumulative vs interval meter readings and that radiation is average W/m², humidity and cloud are percentages, temperature is Celsius, timestamps are in India local time (or explicitly offset-aware). If missing weather fields or different units, prepare them before ETL. Do not guess the settings.
6. `python -m src.database` — initialize SQLite.
7. `python -m src.etl` — build hourly merged CSV and upsert into database. Missing hours remain missing. For a fresh dataset use a new database; do not overwrite your old DB without backup.
8. `python -m src.features` — create feature CSV.
9. `python -m src.train` — fit and compare previous-day baseline, linear, random forest, gradient boosting. Select by validation MAE. Test via recursive 24-hour forecasts using observed weather (not archived forecast weather). The selected model is refitted on train+validation for the reported test score, then refitted on all stored hours for deployment. If baseline wins it is deployed as a baseline, not a fitted ML estimator. Fit requires sufficient contiguous data, preferably months.
10. `python -m src.evaluate` — display metrics. Choose a historical start in test period with 168 prior complete consumption hours and subsequent weather for requested horizon.
11. `python run_forecast.py --start "YYYY-MM-DD HH:00:00" --hours 24 --capacity 3 --scenario-days 30` — replace placeholder date. Output reports/forecast.csv and JSON. Monthly scenario is scaled forecast, not a full monthly forecast. Demo tariff is fictional; configure verified rates and applicable charges before actual billing.
12. `python -m pytest -q` — run tests (ETL, training/retraining, API). Tests use a temporary database and model, never your real files.
13. `python -m uvicorn main:app --port 8000` — open http://localhost:8000/docs for API testing.
14. For new data prepare hourly CSV with timestamp,consumption_kwh,temperature,humidity,cloud,radiation, interval-start timestamp. `python -m src.update_model --csv path/to/new.csv` appends new records and attempts retraining. If data is added but retraining fails, fix data and use `python -m src.update_model` without re-importing. A candidate of the same model type is compared with the previous model on the last complete new day; the old model is retained if candidate is worse. An accepted candidate is refitted on all hours, including that comparison day, before deployment. API /readings and /retrain offer equivalent separate steps.
15. Live mode: set verified coordinates, supply readings through the last completed hour (up to 3 hours behind is accepted); `python run_forecast.py --mode live --hours 24 --capacity 3`. Historical datasets without recent readings must use historical mode. Network service not tested here.

API endpoints: GET /health, GET /model/info, POST /predict, POST /bill (monthly totals), POST /readings, POST /retrain. /predict returns energy totals and hourly chart rows. The main Express backend should call these endpoints later. Use local development only; no auth or production deployment setup included.

Optional environment overrides: `HOMESOLAR_DB`, `HOMESOLAR_MODEL`, `HOMESOLAR_REPORTS` (paths) for isolated experiments. Defaults are `../database/homesolar.db`, `models/consumption_model.joblib`, `reports/`.
