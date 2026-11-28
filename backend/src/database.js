const Database = require('better-sqlite3');
const path = require('path');
const DB_PATH = path.resolve(__dirname, '..', process.env.DATABASE_PATH || '../database/homesolar.db');
let db = null;
// One read-only connection, opened on first use (the Python service creates the file).
function read(sql, ...params){
  if (!db) db = new Database(DB_PATH, {readonly:true, fileMustExist:true});
  try { return db.prepare(sql).all(...params); }
  catch (err) { if (err.code === 'SQLITE_CANTOPEN' || err.code === 'SQLITE_NOTADB') { db.close(); db = null; } throw err; }
}
module.exports = read;
