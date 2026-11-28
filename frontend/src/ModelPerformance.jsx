// Model tab: performance graphs of the deployed model and its adaptive training history.
// Data: GET /api/model/performance. The predicted-vs-actual rows are the exact held-out predictions
// the saved metrics were computed from (recorded at training time), so graphs and metrics always agree.
import React, {useEffect, useState} from 'react';
import {ResponsiveContainer, LineChart, Line, CartesianGrid, XAxis, YAxis, Tooltip, Legend} from 'recharts';
import {api} from './api.js';

const fmt = (v, d = 4) => v == null || !Number.isFinite(Number(v)) ? '—' : Number(v).toFixed(d);
const stamp = v => v ? String(v).replace('T', ' ').slice(0, 16) : '—';
const colors = ['#2563eb', '#d97706', '#15803d', '#9333ea'];
const dashes = [undefined, '8 4', '2 3', '12 3 3 3'];          // tell series apart without colour
const animate = !(typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches);
const MiB = b => b == null ? null : b / 1048576;
const NAMES = {previous_day: 'Previous-day baseline', linear: 'Linear regression', random_forest: 'Random forest', gradient_boosting: 'Gradient boosting'};

function Graph({title, rows, series, unit = '', domain, summary, note}) {
  const has = rows.some(r => series.some(([k]) => r[k] != null));
  return <section className="panel"><h2>{title}</h2>
    {has ? <div className="chart" role="img" aria-label={summary}>
      <ResponsiveContainer width="100%" height={290}><LineChart data={rows}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb"/><XAxis dataKey="label" minTickGap={40} interval={rows.length <= 12 ? 0 : "preserveStartEnd"} padding={{left: 30, right: 30}}/>
        <YAxis domain={domain || ['auto', 'auto']} unit={unit} width={80}/><Tooltip/><Legend/>
        {series.map(([key, name], i) => <Line key={key} type="linear" dataKey={key} name={name} stroke={colors[i]} strokeWidth={2}
          strokeDasharray={dashes[i]} dot={rows.length <= 30} connectNulls={false} isAnimationActive={animate}/>)}
      </LineChart></ResponsiveContainer></div> : <p>No data recorded yet.</p>}
    {note && <p className="muted">{note}</p>}
  </section>;
}

// Optional measured solar CSV (timestamp,solar_kwh). Parsed in the browser only; never uploaded.
async function parseSolarCsv(file) {
  const lines = (await file.text()).replace(/^\uFEFF/, '').trim().split(/\r?\n/);
  const head = lines.shift().split(',').map(s => s.trim());
  const ti = head.indexOf('timestamp'), vi = head.indexOf('solar_kwh');
  if (ti < 0 || vi < 0) throw Error('Required columns: timestamp,solar_kwh');
  const map = {};
  for (const line of lines) {
    if (!line.trim()) continue;
    const c = line.split(',').map(s => s.trim()), t = c[ti], v = Number(c[vi]);
    if (!/(Z|[+-]\d\d:\d\d)$/.test(t || '') || !Number.isFinite(Date.parse(t)) || c[vi] === '' || !Number.isFinite(v) || v < 0)
      throw Error('Use timezone-aware hourly timestamps (e.g. 2021-03-01T10:00:00+05:30) and non-negative solar_kwh.');
    const k = new Date(t).toISOString();
    if (k in map) throw Error(`Duplicate solar timestamp ${t}`);
    map[k] = v;
  }
  return map;
}

export default function ModelPerformance({refresh}) {
  const [data, setData] = useState(null), [error, setError] = useState('');
  const [capacity, setCapacity] = useState(3), [pr, setPr] = useState(0.8);
  const [solar, setSolar] = useState({}), [solarError, setSolarError] = useState('');
  useEffect(() => {
    let active = true; setError(''); setData(null);
    api('/model/performance').then(r => { if (active) setData(r); }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [refresh]);

  if (error) return <section className="panel"><h2>Performance graphs</h2><p role="alert">{error}</p></section>;
  if (!data) return <section className="panel" role="status">Loading performance graphs…</section>;

  const report = data.report || {};
  const isUpdate = data.evaluation_kind === 'update';
  const rows = data.rows.map(r => ({
    ...r, label: stamp(r.timestamp), absolute_error: Math.abs(r.actual - r.predicted),
    estimated_solar: r.radiation == null ? null : Math.max(0, r.radiation) * capacity * pr / 1000,
    measured_solar: solar[new Date(r.timestamp).toISOString()] ?? null,
  }));
  const mae = rows.length ? rows.reduce((a, r) => a + r.absolute_error, 0) / rows.length : null;
  const worst = rows.reduce((w, r) => (!w || r.absolute_error > w.absolute_error ? r : w), null);
  const matched = rows.filter(r => r.measured_solar != null && r.estimated_solar != null);
  const solarMAE = matched.length ? matched.reduce((a, r) => a + Math.abs(r.measured_solar - r.estimated_solar), 0) / matched.length : null;

  // Adaptive history: one point per retraining comparison, plus the active model if it came from initial training.
  const updates = data.updates || [];
  const trend = updates.map((u, i) => ({
    time: u.trained_at, label: `Update ${i + 1}`, accepted: u.accepted,
    oldMAE: u.old?.mae, newMAE: u.candidate?.mae, oldRMSE: u.old?.rmse, newRMSE: u.candidate?.rmse, oldR2: u.old?.r2, newR2: u.candidate?.r2,
    training: u.training_rows, newRows: u.new_training_rows, acceptedRows: u.accepted ? u.training_rows : null,
    size: MiB(u.model_bytes), acceptedSize: u.accepted ? MiB(u.model_bytes) : null,
  }));
  const growth = [...trend];
  // Starting point: the initial training run (or the active model, if it is the initial one).
  const init = data.initial || (!updates.some(u => u.trained_at === report.trained_at) ? {...report, model_bytes: data.active_model_bytes} : null);
  if (init && !updates.some(u => u.trained_at === init.trained_at))
    growth.push({time: init.trained_at, label: `Initial (${NAMES[init.selected] || init.selected})`, training: init.training_rows, acceptedRows: init.training_rows,
                 size: MiB(init.model_bytes), acceptedSize: MiB(init.model_bytes)});
  growth.sort((a, b) => Date.parse(a.time) - Date.parse(b.time));
  const accepted = updates.filter(u => u.accepted).length;
  const listTrend = (k1, k2) => trend.map(t => `${t.label}: previous ${fmt(t[k1])}, candidate ${fmt(t[k2])} (${t.accepted ? 'accepted' : 'rejected'})`).join('; ');
  const span = rows.length ? `${stamp(rows[0].timestamp)} to ${stamp(rows.at(-1).timestamp)} IST` : '';

  return <>
    <section className="panel"><h2>Evaluation overview</h2>
      <div className="cards">
        <div className="stat">Deployed model<strong style={{fontSize: '1.05rem'}}>{NAMES[report.selected] || report.selected || '—'}</strong></div>
        <div className="stat">Training rows<strong>{report.training_rows ?? '—'}</strong></div>
        <div className="stat">Held-out hours<strong>{rows.length || '—'}</strong></div>
        <div className="stat">Held-out MAE<strong>{fmt(mae)} <small>kWh</small></strong></div>
        <div className="stat">Model size<strong>{fmt(MiB(data.active_model_bytes), 2)} <small>MiB</small></strong></div>
        <div className="stat">Adaptive updates<strong>{updates.length} <small>({accepted} accepted)</small></strong></div>
      </div>
      {data.warning ? <p role="alert" className="error">{data.warning}</p> :
        <p className="muted">{isUpdate
          ? 'Held-out window: the comparison day of the latest accepted adaptive update. The previous model is shown on the same day.'
          : 'Held-out window: the test set (last 15% of hours), predicted by the selected model trained on the first 85%.'} Predictions are recursive 24-hour forecasts using recorded weather, not live weather forecasts. They were saved when the metrics were computed, so the graphs match the reported MAE exactly.</p>}
    </section>

    <Graph title="Electricity consumption: predicted vs actual (kWh)" rows={rows}
      series={[['actual', 'Actual'], ['predicted', isUpdate ? 'Deployed (candidate) model' : 'Predicted'], ...(isUpdate ? [['previous', 'Previous model']] : [])]}
      summary={`Line chart of actual and predicted hourly electricity consumption over ${rows.length} held-out hours, ${span}. Mean absolute error ${fmt(mae)} kWh.`}/>
    <Graph title="Hourly absolute error (kWh)" rows={rows} series={[['absolute_error', 'Absolute error']]} domain={[0, 'auto']}
      summary={`Line chart of hourly absolute prediction error over ${rows.length} hours. Mean ${fmt(mae)} kWh; largest ${fmt(worst?.absolute_error)} kWh at ${stamp(worst?.timestamp)}.`}
      note={worst ? `Largest error: ${fmt(worst.absolute_error)} kWh at ${stamp(worst.timestamp)} IST.` : null}/>

    <section className="panel"><h2>Solar comparison settings</h2>
      <div className="formgrid">
        <label>Panel capacity (kWp)<input type="number" min="0" max="100" step="0.1" value={capacity} onChange={e => setCapacity(Math.min(100, Math.max(0, Number(e.target.value))))}/></label>
        <label>Performance ratio<input type="number" min="0.01" max="1" step="0.01" value={pr} onChange={e => setPr(Math.min(1, Math.max(0.01, Number(e.target.value))))}/></label>
        <label>Measured solar CSV (optional)<input type="file" accept=".csv" onChange={async e => { setSolar({}); setSolarError(''); try { if (e.target.files[0]) setSolar(await parseSolarCsv(e.target.files[0])); } catch (err) { setSolarError(err.message); } }}/></label>
      </div>
      <p className="muted">Estimated solar = observed radiation × kWp × performance ratio. There is no measured generation in the dataset; to compare, upload a CSV with columns timestamp,solar_kwh. It is read in your browser only.</p>
      {solarError && <p role="alert" className="error">{solarError}</p>}
      <p>{matched.length ? `${matched.length} matched hours · Solar MAE ${fmt(solarMAE)} kWh` : 'No measured solar readings loaded.'}</p>
    </section>
    <Graph title="Solar generation: estimated vs measured (kWh)" rows={rows} series={[['estimated_solar', 'Estimated'], ['measured_solar', 'Measured (if uploaded)']]}
      summary={`Line chart of estimated hourly solar generation for a ${capacity} kWp system over the held-out hours${matched.length ? `, compared with ${matched.length} measured hours (MAE ${fmt(solarMAE)} kWh)` : ''}.`}/>

    <Graph title="Adaptive training: MAE before and after each update (kWh)" rows={trend} series={[['oldMAE', 'Previous model'], ['newMAE', 'Candidate']]}
      summary={`MAE per adaptive update. ${listTrend('oldMAE', 'newMAE')}`}
      note="Lower is better. A candidate is deployed only if its MAE is not worse than the previous model's on the same day."/>
    <Graph title="Adaptive training: RMSE (kWh)" rows={trend} series={[['oldRMSE', 'Previous model'], ['newRMSE', 'Candidate']]}
      summary={`RMSE per adaptive update. ${listTrend('oldRMSE', 'newRMSE')}`}/>
    <Graph title="Adaptive training: R²" rows={trend} series={[['oldR2', 'Previous model'], ['newR2', 'Candidate']]}
      summary={`R² per adaptive update. ${listTrend('oldR2', 'newR2')}`}
      note="R² on a single 24-hour day is noisy and can be negative; compare the two models within an update, not across updates."/>
    <Graph title="Training data growth (feature rows)" rows={growth} domain={[0, 'auto']}
      series={[['training', 'Training rows'], ['acceptedRows', 'Deployed (accepted)'], ['newRows', 'New rows in update']]}
      summary={`Training rows over time: ${growth.map(g => `${g.label} ${g.training ?? '—'}`).join('; ')}.`}/>
    <Graph title="Serialized model size (MiB)" rows={growth} domain={[0, 'auto']} series={[['size', 'Candidate / active'], ['acceptedSize', 'Deployed (accepted)']]}
      summary={`Model size over time: ${growth.map(g => `${g.label} ${fmt(g.size, 2)} MiB`).join('; ')}.`}
      note="Size of the saved estimator only (not the dataset or RAM). The previous-day baseline stores no model (0 MiB). Models trained before size logging was added show no point; missing is not zero."/>
  </>;
}
