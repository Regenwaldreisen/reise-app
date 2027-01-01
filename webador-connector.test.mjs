import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {initState,redeem,checkToken,PAYMENTS_ENABLED} from './sales-backend.mjs';
import {initConnector,applySyntheticCSV,inspectTestDelivery,parseSyntheticCSV,PRODUCT,LIVE_CONNECTION_ENABLED} from './webador-connector.mjs';
const here=dirname(fileURLToPath(import.meta.url));
const fixture=readFileSync(join(here,'webador-fixture.csv'),'utf8');
const head=fixture.split('\n')[0];
const base=['SYNTHETIC_TEST_ONLY','TEST-ABC',1,'paid',PRODUCT.key,PRODUCT.title,'EUR',1990,1,1,1990,'test@example.invalid'];
const csv=(...rows)=>head+'\n'+rows.map(r=>r.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(',')).join('\n')+'\n';
function row(changes={}){const r=[...base];for(const [k,v] of Object.entries(changes))r[+k]=v;return r}
function stage(fn){const dir=mkdtempSync(join(tmpdir(),'rr-webador-'));let state=initState(dir);try{fn({dir,state,c:initConnector(state,dir),reopen(){state.close();state=initState(dir);return initConnector(state,dir)}})}finally{state.close();rmSync(dir,{recursive:true,force:true})}}
test('simulation only, no live payment or live connector',()=>{assert.equal(PAYMENTS_ENABLED,false);assert.equal(LIVE_CONNECTION_ENABLED,false);assert.equal(PRODUCT.amountMinor,1990);assert.equal(PRODUCT.currency,'EUR')});
test('fixture grants only a paid exact product; duplicate does not issue twice; restart maintains code',()=>stage(({state,c,reopen})=>{
 const a=applySyntheticCSV(c,fixture);assert.equal(a.issued,1);assert.equal(a.held,1);assert.equal(a.ignored,1);
 assert.equal(inspectTestDelivery(c,'TEST-001'),null);assert.equal(inspectTestDelivery(c,'TEST-003'),null);
 const delivery=inspectTestDelivery(c,'TEST-002');assert.equal(delivery.to,'traveller@example.invalid');
 const token=redeem(state,delivery.recoveryCode);assert.equal(checkToken(state,token).sub,delivery.licenceId);
 assert.equal(applySyntheticCSV(c,fixture).issued,0);
 assert.equal(state.db.prepare('SELECT count(*) n FROM test_licences').get().n,1);
 assert.equal(state.db.prepare('SELECT count(*) n FROM webador_test_outbox').get().n,1);
 const dbDump=JSON.stringify(state.db.prepare('SELECT * FROM test_licences').all())+JSON.stringify(state.db.prepare('SELECT * FROM webador_test_orders').all())+JSON.stringify(state.db.prepare('SELECT * FROM webador_test_outbox').all());
 assert(!dbDump.includes(delivery.recoveryCode));
 const reopened=reopen();assert.equal(inspectTestDelivery(reopened,'TEST-002').recoveryCode,delivery.recoveryCode);
 assert.equal(applySyntheticCSV(reopened,fixture).issued,0);
}));
test('pending can become paid; refund revokes; stale and later paid records cannot revive it',()=>stage(({state,c})=>{
 assert.equal(applySyntheticCSV(c,csv(row({3:'pending',10:0}))).held,1);
 assert.equal(applySyntheticCSV(c,csv(row({2:2}))).issued,1);
 const delivery=inspectTestDelivery(c,'TEST-ABC'),token=redeem(state,delivery.recoveryCode);
 assert(token);assert.equal(applySyntheticCSV(c,csv(row({2:3,3:'refunded',10:0}))).revoked,1);
 assert.equal(redeem(state,delivery.recoveryCode),null);assert.equal(checkToken(state,token),null);
 assert.equal(inspectTestDelivery(c,'TEST-ABC'),null);
 assert.equal(applySyntheticCSV(c,csv(row({2:2}))).issued,0);
 assert.equal(applySyntheticCSV(c,csv(row({2:4}))).issued,0);
}));
test('wrong amounts, CHF, mixed baskets, wrong quantities, pending, wrong title or product are not granted',()=>stage(({state,c})=>{
 const variants=[{7:1989},{10:1991},{6:'CHF'},{8:2},{9:2},{3:'pending',10:0},{4:'OTHER'},{5:'Falsches Produkt'},{3:'failed'}];
 const a=applySyntheticCSV(c,csv(...variants.map((v,i)=>row({1:'TEST-X'+i,...v}))));assert.equal(a.issued,0);assert.equal(state.db.prepare('SELECT count(*) n FROM test_licences').get().n,0);
}));
test('non-synthetic/live feed and malformed input fail closed; conflict rolls back batch',()=>stage(({state,c})=>{
 for(const malformed of [csv(row({0:'LIVE'})),csv(row({1:'REAL-123'})),csv(row({11:'real@domain.ch'})),csv(row({7:'19.90'})),csv(row({3:'paid?' })), 'order_id,status\n123,paid', head+'\n"unterminated'])assert.throws(()=>applySyntheticCSV(c,malformed));
 assert.throws(()=>applySyntheticCSV(c,csv(row(),row({10:1991}))),/Conflicting/);
 assert.equal(state.db.prepare('SELECT count(*) n FROM test_licences').get().n,0);
}));
test('terminal cancellation before paid blocks issue; cancelled, refunded and chargeback revoke; missing snapshots do not',()=>stage(({state,c})=>{
 assert.equal(applySyntheticCSV(c,csv(row({3:'cancelled',10:0}))).issued,0);
 assert.equal(applySyntheticCSV(c,csv(row({2:2}))).issued,0);
 for(const [i,s] of ['cancelled','refunded','chargeback'].entries()){
  let id='TEST-Z'+i;assert.equal(applySyntheticCSV(c,csv(row({1:id}))).issued,1);
  const delivery=inspectTestDelivery(c,id);assert.equal(applySyntheticCSV(c,head+'\n').revoked,0);assert(redeem(state,delivery.recoveryCode));
  assert.equal(applySyntheticCSV(c,csv(row({1:id,2:2,3:s,10:0}))).revoked,1);assert.equal(redeem(state,delivery.recoveryCode),null);
 }
}));
test('quoted CSV and CRLF; changed paid status blocks existing recovery',()=>stage(({state,c})=>{
 assert.equal(parseSyntheticCSV(csv(row()).replaceAll('\n','\r\n')).length,1);
 applySyntheticCSV(c,csv(row()));const d=inspectTestDelivery(c,'TEST-ABC');
 assert.equal(applySyntheticCSV(c,csv(row({2:2,3:'pending',10:0}))).revoked,1);assert.equal(redeem(state,d.recoveryCode),null);
}));
