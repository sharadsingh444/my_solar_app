// Example plugin and template for cross-dev teams: copy this folder, rename it, change id/name/Component.
import React, {useEffect, useState} from 'react';
import {ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, Legend, CartesianGrid} from 'recharts';

const hourLabel = h => `${String(h).padStart(2, '0')}:00`;

function ApplianceTiming({api, forecast}) {
  const [profile, setProfile] = useState(null), [error, setError] = useState('');
  const [kwh, setKwh] = useState(1);
  useEffect(() => { api('/plugins/appliance-timing/profile').then(r => setProfile(r.profile)).catch(e => setError(e.message)); }, [api]);
  // Best hours: most forecast excess solar, then least forecast household demand.
  const hours = (forecast?.hourly || []).map(r => ({...r, spare: Math.max(0, (r.solar_kwh || 0) - (r.consumption_kwh || 0))}));
  const best = [...hours].sort((a, b) => b.spare - a.spare || a.consumption_kwh - b.consumption_kwh).slice(0, 3);
  return <>
    <section className="panel" aria-labelledby="at-best">
      <h2 id="at-best">Best hours to run a heavy appliance</h2>
      {!forecast ? <p>Generate a forecast in the Forecast tab first; this plugin reads its hourly solar and demand.</p> : <>
        <label className="narrow">Appliance energy per run (kWh)<input type="number" min="0.1" max="10" step="0.1" value={kwh} onChange={e => setKwh(e.target.value)}/></label>
        <ol>{best.map(r => <li key={r.timestamp}><strong>{String(r.timestamp).replace('T', ' ').slice(0, 16)}</strong>: {r.spare.toFixed(3)} kWh spare solar forecast, so about {Math.min(100, r.spare / Number(kwh) * 100).toFixed(0)}% of one run could come from solar.</li>)}</ol>
      </>}
    </section>
    <section className="panel" aria-labelledby="at-profile">
      <h2 id="at-profile">Typical demand by hour of day</h2>
      {error && <p role="alert" className="error">{error}</p>}
      {profile && <>
        <p className="muted" id="at-profile-desc">Average stored consumption for each hour (IST). Highest: {hourLabel(profile.reduce((a, b) => b.mean_kwh > a.mean_kwh ? b : a).hour)}.</p>
        <div role="img" aria-labelledby="at-profile at-profile-desc"><ResponsiveContainer width="100%" height={240}><BarChart data={profile.map(p => ({...p, label: hourLabel(p.hour)}))}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="label" interval={2}/><YAxis unit=" kWh" width={75}/><Tooltip formatter={v => Number(v).toFixed(3)}/><Legend/><Bar dataKey="mean_kwh" name="Average demand (kWh)" fill="#2563eb"/></BarChart></ResponsiveContainer></div>
      </>}
    </section>
  </>;
}

export default {
  id: 'appliance-timing',
  name: 'Appliance timing (example)',
  description: 'Example plugin: uses the latest forecast and a backend plugin route to suggest when to run heavy appliances.',
  Component: ApplianceTiming,
};
