# Writing a Home-Solar plugin

Plugins run **inside** the Home-Solar app: they get their own page in the **Plugins** tab and, if needed, their own backend routes under `/api/plugins/<id>`. A working example is included: `appliance-timing`. Copy it as your starting point.

**API reference:** start the backend and open <http://127.0.0.1:5000/api/docs/> (Swagger UI). The raw spec is at <http://127.0.0.1:5000/api/openapi.json> (OpenAPI 3.1).

## 1. Frontend part (required)

Create `frontend/src/plugins/<id>/index.jsx` (`<id>` = lowercase letters, digits, hyphens). It is picked up automatically; no other file needs editing.

```jsx
import React from 'react';

function BatteryPlanner({api, houseId, forecast}) {
  // forecast: latest result from the Forecast tab, or null if none generated yet
  //   forecast.hourly[i] = {timestamp, consumption_kwh, solar_kwh, grid_kwh, export_kwh, self_use_kwh, ...}
  //   forecast.totals, forecast.monthly_scenario (bill)
  // api(path, body?): Home-Solar REST client. GET without body, POST with body. Paths are relative to /api.
  //   e.g. await api('/predict', {start, forecast_hours: 24, panel_capacity_kw: 3})
  //        await api('/plugins/battery/schedule', {...})   // your own backend route
  return <section className="panel"><h2>Battery schedule</h2>…</section>;
}

export default {
  id: 'battery',                       // must be unique
  name: 'Battery scheduler',           // button label in the Plugins tab
  description: 'One line shown under the plugin list.',
  Component: BatteryPlanner,
};
```

Use the existing CSS classes (`panel`, `primary`, `secondary`, `muted`, `cards`, `stat`, `tablewrap`, `formgrid`) so the plugin matches the app. `recharts` is already installed for charts; give each chart a legend and a text summary. A crash inside your component is caught and shown as an error; it does not break the rest of the app.

## 2. Backend part (optional)

Create `backend/plugins/<id>/index.js` with the **same** `<id>`. It is mounted at `/api/plugins/<id>` when the backend starts.

```js
module.exports = {
  name: 'Battery scheduler',
  description: 'Charge/discharge schedule from Home-Solar forecasts.',
  register(router, {read, ml, dataDir}) {
    // read(sql, ...params): read-only SQL on the Home-Solar database (tables: readings, households)
    // ml(method, url, body): call the Python ML service directly, e.g. ml('POST', '/predict', {...})
    // dataDir: writable folder for your own files, e.g. your own SQLite database
    router.post('/schedule', async (req, res) => {
      const forecast = await ml('POST', '/predict', req.body);
      res.json({/* your schedule */});
    });
  },
};
```

Errors thrown in a route (including async ones) return JSON `{error}` through the app's error handler. Your plugin must not write to the Home-Solar `readings` table; keep your own data in `dataDir` (ignored by git). `GET /api/plugins` lists loaded backend plugins and any load errors.

## 3. Run and check

Restart the backend (`npm start` in `backend`) after adding a backend plugin; the frontend dev server (`npm run dev`) picks up new plugin folders on reload. Open the **Plugins** tab and select your plugin.

## Data notes

- All times are IST; an hourly timestamp is the **start** of its hour.
- `consumption_kwh: null` means a missing reading, not zero.
- Solar is an estimate (capacity × radiation/1000 × performance ratio), not measured output.
- Historical mode only: the dataset is from 2021. Get valid start times from `GET /api/forecast/dates`.
