require('dotenv').config({path:require('path').join(__dirname,'.env')});
const app = require('./src/app');
// HOST=0.0.0.0 lets another team's plugin server on the same network reach this API (default: this computer only).
const host = process.env.HOST || '127.0.0.1', port = Number(process.env.PORT || 5000);
app.listen(port, host, () => console.log(`Home-Solar backend ready on http://${host}:${port}`));
