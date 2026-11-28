const express = require('express');
const cors = require('cors');
const ml = require('./ml.service');
const read = require('./database');
const app = express();
// Vite dev server is reachable as localhost or 127.0.0.1; allow both (or FRONTEND_URL if set).
app.use(cors({origin:process.env.FRONTEND_URL || ['http://localhost:5173','http://127.0.0.1:5173']}));
app.use(express.json({limit:'50mb'}));
// Published API: OpenAPI 3.1 spec (openapi.json) and interactive Swagger UI.
const swaggerUi = require('swagger-ui-express');
const spec = require('../openapi.json');
app.get('/api/openapi.json',(req,res)=>res.json(spec));
app.use('/api/docs',swaggerUi.serve,swaggerUi.setup(spec,{customSiteTitle:'Home-Solar API'}));
function bad(message){const e=new Error(message);e.status=400;throw e;}
app.get('/api/health',async(req,res)=>{
 // Report the backend as running even when the Python service is down.
 try{res.json({status:'running',ml:await ml('GET','/health')});}catch(e){res.json({status:'running',ml:null,ml_error:'Python service unavailable'});}
});
app.get('/api/households',(req,res)=>res.json(read('SELECT * FROM households')));
app.get('/api/households/:id',(req,res)=>{const rows=read('SELECT * FROM households WHERE house_id=?',req.params.id);if(!rows.length)return res.status(404).json({error:'Unknown household'});res.json(rows[0]);});
app.get('/api/readings/:id',(req,res)=>{
 if(!read('SELECT 1 FROM households WHERE house_id=?',req.params.id).length)return res.status(404).json({error:'Unknown household'});
 const limit=Number(req.query.limit || 168);if(!Number.isInteger(limit)||limit<1||limit>10000)bad('limit must be 1–10000');
 res.json(read('SELECT * FROM readings ORDER BY timestamp DESC LIMIT ?',limit).reverse());
});
// Valid historical start timestamps for a horizon: 168 consecutive prior hours with consumption, then `hours`
// consecutive hours with weather. Prefix counts make each check O(1), so the scan is linear in the readings.
function validStarts(hours){
 const rows=read('SELECT timestamp,consumption_kwh,temperature,humidity,radiation FROM readings ORDER BY timestamp');
 const n=rows.length,ts=rows.map(r=>Date.parse(r.timestamp));
 const gapOk=[0],used=[0],wx=[0];
 for(let k=0;k<n;k++){
  gapOk.push(gapOk[k]+(k+1<n&&ts[k+1]-ts[k]===3600000?1:0));
  used.push(used[k]+(rows[k].consumption_kwh!==null?1:0));
  wx.push(wx[k]+(rows[k].temperature!==null&&rows[k].humidity!==null&&rows[k].radiation!==null?1:0));
 }
 const dates=[];
 for(let i=168;i+hours<=n;i++){
  const a=i-168,b=i+hours-1;
  if(gapOk[b]-gapOk[a]===b-a && used[i]-used[a]===168 && wx[i+hours]-wx[i]===hours) dates.push(rows[i].timestamp);
 }
 return dates;
}
app.get('/api/forecast/dates',(req,res)=>{
 const hours=Number(req.query.hours || 24);if(!Number.isInteger(hours)||hours<1||hours>168)bad('hours must be 1–168');
 res.json({dates:validStarts(hours)});
});
// Battery-plugin (SolarSync) API in the format that team requested; backed by our model, solar estimate and tariff.
app.use('/v1',require('./v1')({read,ml,validStarts}));
// Backend plugins: each folder in backend/plugins exports register(router, ctx); mounted at /api/plugins/<folder>.
const plugins=require('./plugins')(app,{read,ml});
app.get('/api/plugins',(req,res)=>res.json({plugins}));
app.use((req,res)=>res.status(404).json({error:'Route not found'}));
app.use((err,req,res,next)=>{if(err.response)return res.status(err.response.status).json({error:err.response.data.detail || err.response.data});if(err.isAxiosError)return res.status(502).json({error:'Python service unavailable or timed out'});res.status(err.status||500).json({error:err.status?err.message:'Backend error: '+err.message});});
module.exports=app;
