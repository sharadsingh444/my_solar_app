const fs = require('fs');
const path = require('path');
const express = require('express');

const PLUGIN_DIR = path.resolve(__dirname, '..', 'plugins');

// Load every backend/plugins/<id>/index.js. A plugin exports
// { name, description, register(router, ctx) } and gets its own router at /api/plugins/<id>.
// ctx.read(sql, ...params): read-only SQL on the Home-Solar database
// ctx.ml(method, url, body): call the Python ML service (e.g. ctx.ml('POST','/predict',{...}))
// ctx.dataDir: a writable folder for the plugin's own files (e.g. its own SQLite database)
module.exports = function loadPlugins(app, base) {
  const loaded = [];
  if (!fs.existsSync(PLUGIN_DIR)) return loaded;
  for (const id of fs.readdirSync(PLUGIN_DIR).sort()) {
    const entry = path.join(PLUGIN_DIR, id, 'index.js');
    if (!/^[a-z0-9-]+$/.test(id) || !fs.existsSync(entry)) continue;
    try {
      const plugin = require(entry);
      if (typeof plugin.register !== 'function') throw new Error('missing register(router, ctx)');
      const router = express.Router();
      const dataDir = path.join(PLUGIN_DIR, id, 'data');
      fs.mkdirSync(dataDir, {recursive: true});
      plugin.register(router, {...base, dataDir});
      app.use(`/api/plugins/${id}`, router);
      loaded.push({id, name: plugin.name || id, description: plugin.description || '', base_url: `/api/plugins/${id}`});
      console.log(`Plugin loaded: ${id}`);
    } catch (err) {
      // A broken plugin must not stop the base app.
      console.error(`Plugin ${id} failed to load: ${err.message}`);
      loaded.push({id, error: err.message});
    }
  }
  return loaded;
};
