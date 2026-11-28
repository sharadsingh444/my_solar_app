// Frontend plugin registry. Every folder plugins/<id>/index.jsx is picked up automatically at build time.
// A plugin's index.jsx default-exports: { id, name, description, Component }.
// Component receives props: { api, houseId, forecast }
//   api(path, body?)  -> calls the Home-Solar REST API (GET without body, POST with body); see /api/docs
//   houseId           -> current household, e.g. 'BR02'
//   forecast          -> latest result from the Forecast tab (hourly consumption/solar/grid rows, totals, bill) or null
const modules = import.meta.glob('./*/index.jsx', {eager: true});

export const plugins = Object.entries(modules)
  .map(([path, mod]) => ({...mod.default, folder: path.split('/')[1]}))
  .filter(p => p && p.id && p.name && typeof p.Component === 'function')
  .sort((a, b) => a.name.localeCompare(b.name));
