// Example backend plugin. Template for cross-dev teams: copy this folder and rename it.
module.exports = {
  name: 'Appliance timing (example)',
  description: 'Average hourly demand profile from stored readings, used to suggest when to run heavy appliances.',
  register(router, {read}) {
    // GET /api/plugins/appliance-timing/profile -> mean consumption for each hour of day (IST)
    router.get('/profile', (req, res) => {
      const rows = read(`SELECT CAST(substr(timestamp, 12, 2) AS INTEGER) AS hour,
                                AVG(consumption_kwh) AS mean_kwh, COUNT(consumption_kwh) AS samples
                         FROM readings WHERE consumption_kwh IS NOT NULL GROUP BY hour ORDER BY hour`);
      res.json({profile: rows});
    });
  },
};
