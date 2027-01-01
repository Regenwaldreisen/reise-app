// LOCAL TEST ONLY. No Webador URLs, real data, payments, mail or webhooks.
// Input is an explicitly synthetic, normalized CSV contract, NOT Webador's raw CSV.
import {createHash,createHmac,randomBytes} from 'node:crypto';
import {readFileSync,writeFileSync,existsSync,mkdirSync,statSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {initState,redeem,revokeTest,PAYMENTS_ENABLED} from './sales-backend.mjs';
export const LIVE_CONNECTION_ENABLED=false;
export const PRODUCT=Object.freeze({key:'RR-APP-PLUS',title:'Regenwaldreisen Plus – App-Freischaltung',currency:'EUR',amountMinor:1990});
const columns=['environment','orderId','revision','status','productKey','productTitle','currency','unitMinor','quantity','itemCount','paidMinor','customerEmail'];
const statuses=new Set(['pending','paid','failed','cancelled','refunded','chargeback']);
const terminal=new Set(['cancelled','refunded','chargeback']);
const sha=s=>createHash('sha256').update(s).digest('hex');
const fail=()=>{throw Error('Invalid or unsupported synthetic order feed (no changes).')};
function readCSV(text){
 if(typeof text!=='string'||Buffer.byteLength(text)>1024*1024)fail();
 const rows=[];let row=[],cell='',quoted=false,closed=false;
 function push(){row.push(cell);cell='';closed=false}
 function line(){push();rows.push(row);row=[]}
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(quoted){if(c==='"'){if(text[i+1]==='"'){cell+='"';i++}else{quoted=false;closed=true}}else cell+=c;continue}
  if(c===',' ){push();continue}
  if(c==='\n'||c==='\r'){if(c==='\r'&&text[i+1]==='\n')i++;line();continue}
  if(closed)fail();
  if(c==='"'){if(cell!=='')fail();quoted=true}else cell+=c;
 }
 if(quoted)fail();if(cell||row.length||closed)line();
 return rows;
}
const num=s=>{if(!/^(0|[1-9][0-9]{0,9})$/.test(s))fail();return Number(s)};
export function parseSyntheticCSV(text){
 const rows=readCSV(text.replace(/^\uFEFF/,''));
 if(JSON.stringify(rows.shift())!==JSON.stringify(columns)||rows.length>5000)fail();
 return rows.map(r=>{
  if(r.length!==columns.length)fail();
  const o=Object.fromEntries(columns.map((c,i)=>[c,r[i]]));
  if(o.environment!=='SYNTHETIC_TEST_ONLY'||!/^TEST-[A-Za-z0-9_-]{1,96}$/.test(o.orderId)||!statuses.has(o.status)||!/^[-A-Za-z0-9._+]{1,64}@example\.invalid$/.test(o.customerEmail)||!/^[-A-Z0-9_]{1,40}$/.test(o.productKey)||!o.productTitle.length||o.productTitle.length>200||!/^([A-Z]{3})$/.test(o.currency))fail();
  for(const k of ['revision','unitMinor','quantity','itemCount','paidMinor'])o[k]=num(o[k]);
  if(o.revision<1||o.quantity<1||o.itemCount<1)fail();
  return o;
 });
}
export function initConnector(state,dir){
 if(PAYMENTS_ENABLED||LIVE_CONNECTION_ENABLED)throw Error('Test-only connector cannot run with live payments.');
 mkdirSync(dir,{recursive:true,mode:0o700});
 const path=join(dir,'webador-stage-code-key');
 if(!existsSync(path)){try{writeFileSync(path,randomBytes(32),{mode:0o600,flag:'wx'})}catch(e){if(e.code!=='EEXIST')throw e}}
 const key=readFileSync(path);if(key.length!==32)throw Error('Invalid staging key');
 state.db.exec(`
 CREATE TABLE IF NOT EXISTS webador_test_orders(
 order_id TEXT PRIMARY KEY,revision INTEGER NOT NULL,digest TEXT NOT NULL,
 disposition TEXT NOT NULL,licence_id TEXT UNIQUE,recipient TEXT,
 FOREIGN KEY(licence_id) REFERENCES test_licences(id)
 );
 CREATE TABLE IF NOT EXISTS webador_test_outbox(
 order_id TEXT PRIMARY KEY, licence_id TEXT NOT NULL, status TEXT NOT NULL,
 FOREIGN KEY(order_id) REFERENCES webador_test_orders(order_id)
 );`);
 return {state,key};
}
function codeFor(key,id){return 'RRTEST-'+createHmac('sha256',key).update('regenwaldreisen/webador/test/v1:'+id).digest('base64url')}
function qualifies(o){return o.productKey===PRODUCT.key&&o.productTitle===PRODUCT.title&&o.currency===PRODUCT.currency&&o.unitMinor===PRODUCT.amountMinor&&o.quantity===1&&o.itemCount===1&&o.paidMinor===PRODUCT.amountMinor}
export function applySyntheticCSV(connector,text,now=Date.now()){
 const {state,key}=connector,db=state.db,orders=parseSyntheticCSV(text);
 const counts={issued:0,unchanged:0,held:0,ignored:0,revoked:0,conflicts:0};
 // Atomic batch: malformed CSV is rejected before any DB write. A duplicate ID
 // with a conflicting equal revision rolls back the batch for human review.
 db.exec('BEGIN IMMEDIATE');
 try{
  const get=db.prepare('SELECT * FROM webador_test_orders WHERE order_id=?');
  const save=db.prepare('INSERT INTO webador_test_orders(order_id,revision,digest,disposition,licence_id,recipient) VALUES(?,?,?,?,?,?) ON CONFLICT(order_id) DO UPDATE SET revision=excluded.revision,digest=excluded.digest,disposition=excluded.disposition,licence_id=excluded.licence_id,recipient=excluded.recipient');
  for(const o of orders.sort((a,b)=>a.revision-b.revision)){
   const old=get.get(o.orderId),digest=sha(JSON.stringify(o));
   if(old&&o.revision<old.revision){counts.unchanged++;continue}
   if(old&&o.revision===old.revision){if(old.digest!==digest)throw Error('Conflicting synthetic revision (no changes).');counts.unchanged++;continue}
   // An order ID already identified explicitly as a different product cannot
   // later become an automatic licence. Terminal reversals block re-issuance.
   if(old?.disposition==='terminal'||old?.disposition==='other'){
    save.run(o.orderId,o.revision,digest,old.disposition,old.licence_id,old.recipient);counts.ignored++;continue;
   }
   if(o.productKey!==PRODUCT.key||o.productTitle!==PRODUCT.title){
    if(old?.licence_id){counts.conflicts++;throw Error('Product identity changed (no changes).')}
    save.run(o.orderId,o.revision,digest,'other',null,null);counts.ignored++;continue;
   }
   if(terminal.has(o.status)){
    if(old?.licence_id){revokeTest(state,old.licence_id);db.prepare("UPDATE webador_test_outbox SET status='cancelled' WHERE order_id=?").run(o.orderId);counts.revoked++}
    save.run(o.orderId,o.revision,digest,'terminal',old?.licence_id??null,old?.recipient??null);continue;
   }
   if(old?.licence_id){
    // Hold for human review if a previously paid record changes identity,
    // amount, recipient or loses explicit paid status; do not issue anew.
    if(o.customerEmail!==old.recipient||o.status!=='paid'||!qualifies(o)){
     revokeTest(state,old.licence_id);db.prepare("UPDATE webador_test_outbox SET status='cancelled' WHERE order_id=?").run(o.orderId);
     save.run(o.orderId,o.revision,digest,'terminal',old.licence_id,old.recipient);counts.revoked++;continue;
    }
    save.run(o.orderId,o.revision,digest,'issued',old.licence_id,old.recipient);counts.unchanged++;continue;
   }
   if(o.status!=='paid'||!qualifies(o)){
    save.run(o.orderId,o.revision,digest,'held',null,null);counts.held++;continue;
   }
   // One licence and one outbox entry per order. The test recovery code is
   // derived using a separate server-only secret, stored only as a hash.
   const id=randomBytes(16).toString('base64url'),code=codeFor(key,id);
   db.prepare('INSERT INTO test_licences(id,code_hash,created) VALUES(?,?,?)').run(id,sha(code),Math.floor(now/1000));
   save.run(o.orderId,o.revision,digest,'issued',id,o.customerEmail);
   db.prepare("INSERT INTO webador_test_outbox(order_id,licence_id,status) VALUES(?,?,'queued')").run(o.orderId,id);counts.issued++;
  }
  db.exec('COMMIT');return counts;
 }catch(e){db.exec('ROLLBACK');throw e}
}
// Simulated mail sink: this function never sends email. Use it explicitly
// in a local test to prove that the recovery code is redeemable.
export function inspectTestDelivery(connector,orderId){
 const {state,key}=connector;
 const row=state.db.prepare("SELECT o.licence_id,o.recipient,q.status FROM webador_test_orders o JOIN webador_test_outbox q USING(order_id) WHERE o.order_id=? AND o.disposition='issued'").get(orderId);
 if(!row||row.status!=='queued')return null;
 const code=codeFor(key,row.licence_id);if(!redeem(state,code))return null;
 return {to:row.recipient,subject:'[TEST] Regenwaldreisen Plus',recoveryCode:code,licenceId:row.licence_id};
}
export function readFixture(connector,path){
 if(statSync(path).size>1024*1024)fail();
 return applySyntheticCSV(connector,readFileSync(path,'utf8'));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
 const cmd=process.argv[2],fixture=process.argv[3];
 if(!['once','watch'].includes(cmd)||!fixture){console.error('Use: node webador-connector.mjs once|watch synthetic.csv');process.exitCode=1}
 else{
  const dir=resolve(process.env.RR_STAGE_DATA||'.rr-stage-data'),state=initState(dir),connector=initConnector(state,dir);
  function poll(){try{console.log('[TEST]',readFixture(connector,resolve(fixture)))}catch{console.error('[TEST] Feed rejected or unavailable; no new licence from this pass.');if(cmd==='once')process.exitCode=1}}
  poll();
  if(cmd==='once')state.close();else{
   const interval=setInterval(poll,15000);
   for(const sig of ['SIGINT','SIGTERM'])process.once(sig,()=>{clearInterval(interval);state.close();process.exit(0)});
  }
 }
}
