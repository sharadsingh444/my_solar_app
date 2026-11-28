// /v1 routes requested by the SolarSync battery-plugin team, in the JSON shape they asked for.
// Every number comes from Home-Solar itself: load_kwh is our model's PREDICTION (ML /predict), solar_kwh is our
// solar estimate, price_per_kwh and /v1/tariff come from our UPPCL tariff (ML /tariffs). No recorded usage is
// served as a forecast. Only household BR02 is supported, because the model is trained for BR02.
//   GET /v1/households
//   GET /v1/households/:id/dates            midnight (IST) starts with a full 24 h historical forecast + tomorrow (live)
//   GET /v1/forecast/:id?date=YYYY-MM-DD&panel_kw=3&export_price=0&tariff_category=LMV1_URBAN_DOMESTIC
//   GET /v1/tariff
const express = require('express');

const CATEGORY_IDS = {urban: 'LMV1_URBAN_DOMESTIC', rural: 'LMV1_RURAL_DOMESTIC'};
const CATEGORY_KEYS = Object.fromEntries(Object.entries(CATEGORY_IDS).map(([k, v]) => [v, k]));
const PERFORMANCE_RATIO = 0.8;
const DEFAULT_PANEL_KW = 3;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function fail(status, message) { const e = new Error(message); e.status = status; throw e; }

function tomorrowIST() {
  const today = new Intl.DateTimeFormat('en-CA', {timeZone: 'Asia/Kolkata'}).format(new Date()); // YYYY-MM-DD
  const d = new Date(today + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

function daysInMonth(date) { const [y, m] = date.split('-').map(Number); return new Date(Date.UTC(y, m, 0)).getUTCDate(); }

// Rate paid for the next kWh, given the units billed in the month (UPPCL slabs are monthly, not time-of-day).
function marginalRate(units, slabs) {
  for (const s of slabs) if (s.up_to === null || units <= s.up_to) return s.rate;
  return slabs[slabs.length - 1].rate;
}

module.exports = function v1({read, ml, validStarts}) {
  const r = express.Router();

  function household(id) {
    const rows = read('SELECT house_id FROM households WHERE house_id=?', id);
    if (!rows.length) fail(404, `Unknown household_id ${id}. Home-Solar's model supports BR02 only.`);
  }

  // date -> exact stored timestamp of 00:00 IST that starts a complete 24 h historical forecast
  function historicalDays() {
    const days = new Map();
    for (const t of validStarts(24)) if (t.slice(10) === 'T00:00:00+05:30') days.set(t.slice(0, 10), t);
    return days;
  }

  async function tariffCategory(categoryId) {
    const key = CATEGORY_KEYS[categoryId || CATEGORY_IDS.urban];
    if (!key) fail(400, `tariff_category must be one of ${Object.values(CATEGORY_IDS).join(', ')}`);
    const opts = await ml('GET', '/tariffs');
    return opts.categories.find(c => c.id === key);
  }

  r.get('/households', (req, res) => {
    const days = [...historicalDays().keys()];
    res.json(read('SELECT house_id FROM households').map(h => ({
      household_id: h.house_id, city: 'Bareilly', tariff_category: CATEGORY_IDS.urban, panel_kw: DEFAULT_PANEL_KW,
      first_date: days[0] || null, last_date: days[days.length - 1] || null, days_available: days.length,
      live_forecast_date: tomorrowIST(),
    })));
  });

  r.get('/households/:id/dates', (req, res) => {
    household(req.params.id);
    const days = [...historicalDays().keys()];
    const tomorrow = tomorrowIST();
    if (!days.includes(tomorrow)) days.push(tomorrow);
    res.json(days);
  });

  r.get('/forecast/:id', async (req, res) => {
    household(req.params.id);
    const date = String(req.query.date || '');
    if (!DATE_RE.test(date)) fail(400, 'date must be YYYY-MM-DD');
    const panelKw = req.query.panel_kw === undefined ? DEFAULT_PANEL_KW : Number(req.query.panel_kw);
    if (!(panelKw > 0 && panelKw <= 20)) fail(400, 'panel_kw must be > 0 and <= 20');
    const exportPrice = req.query.export_price === undefined ? 0 : Number(req.query.export_price);
    if (!(exportPrice >= 0)) fail(400, 'export_price must be >= 0');
    const categoryId = req.query.tariff_category || CATEGORY_IDS.urban;
    const category = await tariffCategory(categoryId);

    const start = historicalDays().get(date);
    const mode = start ? 'historical' : date === tomorrowIST() ? 'live' : null;
    if (!mode) fail(404, `No forecast for ${req.params.id} on ${date}. Use a date from /v1/households/${req.params.id}/dates.`);
    const out = await ml('POST', '/predict', {house_id: req.params.id, mode, start: start || null, forecast_hours: 24,
                                               panel_capacity_kw: panelKw, performance_ratio: PERFORMANCE_RATIO});
    const hourly = out.hourly || [];
    if (hourly.length !== 24 || !hourly[0].timestamp.startsWith(date + 'T00:00')) {
      fail(409, `Live forecast covers ${hourly[0] && hourly[0].timestamp}, not ${date} 00:00 IST.`);
    }
    // Slab rate: the predicted day's grid units scaled to the month (the units that are actually billed).
    const monthUnits = out.totals.grid_kwh * daysInMonth(date);
    const rate = marginalRate(monthUnits, category.slabs);
    res.json({
      household_id: req.params.id, date, panel_kw: panelKw, tariff_category: categoryId, export_price_per_kwh: exportPrice,
      hours: hourly.map(h => ({
        hour: Number(h.timestamp.slice(11, 13)), load_kwh: +Number(h.consumption_kwh).toFixed(3),
        solar_kwh: +Number(h.solar_kwh).toFixed(3), price_per_kwh: rate, temperature_c: h.temperature,
      })),
      source: {
        load_kwh: 'Home-Solar model prediction (not recorded usage)',
        solar_kwh: `panel_kw x shortwave radiation / 1000 x ${PERFORMANCE_RATIO}`,
        price_per_kwh: `UPPCL ${category.code} marginal slab rate for ~${Math.round(monthUnits)} predicted grid units this month`,
        mode, weather: mode === 'live' ? out.weather_source : 'recorded M01 weather (historical replay)',
        ...(out.history_source ? {history: out.history_source.note} : {}),
      },
    });
  });

  r.get('/tariff', async (req, res) => {
    const opts = await ml('GET', '/tariffs');
    res.json({
      schema_version: 1, provider: 'UPPCL', currency: 'INR', billing_unit: 'kWh', effective_from: null, effective_to: null,
      source: {description: 'UPPCL FY 2026-27 domestic (LMV-1) non-lifeline base tariffs, as used by Home-Solar.',
               official_document_url: opts.source, verification_status: 'as configured in Home-Solar',
               notes: ['No export (net-metering) credit: export rate 0.', 'Excludes duties, FPPAS, rebates and other adjustments.']},
      categories: opts.categories.map(c => {
        let prev = 0;
        return {
          category_id: CATEGORY_IDS[c.id], tariff_category_code: c.code, name: c.id === 'urban' ? 'Urban Domestic' : 'Rural Domestic',
          consumer_type: 'domestic', location: c.id,
          connected_load_condition_kw: {min: opts.contracted_load_kw.min, max: opts.contracted_load_kw.max},
          energy_charge_type: 'slab-wise_marginal',
          slabs: c.slabs.map(s => { const slab = {from_units_exclusive: prev, to_units_inclusive: s.up_to, rate_per_kwh: s.rate}; prev = s.up_to; return slab; }),
          fixed_charge: {amount: c.fixed_rate_per_kw, unit: 'INR_per_kW_per_month'},
          export_rate_per_kwh: 0, other_charges: [], eligibility_limit_units: null,
          data_status: {complete: true, missing_ranges: [], notes: []},
        };
      }),
    });
  });

  return r;
};
