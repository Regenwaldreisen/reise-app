import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {OFFER,PAYMENTS_ENABLED,initState,issueTest,redeem,checkToken,revokeTest,createStageServer} from './sales-backend.mjs';
import {webcrypto} from 'node:crypto';
test('fixed prices and sales hard disabled',()=>{assert.deepEqual(OFFER.plus.prices,{CHF:1990,EUR:1990});assert.equal(OFFER.plus.kind,'one-time');assert.equal(PAYMENTS_ENABLED,false)});
test('licence recovery, signature, expiry, revocation and isolated checkout',async()=>{
 const tmp=mkdtempSync(join(tmpdir(),'rr-stage-test-'));const state=initState(tmp);const secret=issueTest(state),now=Date.now(),token=redeem(state,secret.code,now);
 assert(token);assert.equal(checkToken(state,token,now).sub,secret.id);assert.equal(redeem(state,'fake'),null);assert.equal(checkToken(state,token,now+31*86400000),null);assert.equal(checkToken(state,token.slice(0,-6)+'abc123',now),null);
 // Browser WebCrypto verifies server's IEEE-P1363 signature.
 const [p,s]=token.split('.'),key=await webcrypto.subtle.importKey('jwk',state.publicKey,{name:'ECDSA',namedCurve:'P-256'},false,['verify']);assert(await webcrypto.subtle.verify({name:'ECDSA',hash:'SHA-256'},key,Buffer.from(s,'base64url'),Buffer.from(p)));
 const row=state.db.prepare('SELECT * FROM test_licences').get();assert(!JSON.stringify(row).includes(secret.code));
 const server=createStageServer({state,site:dirname(fileURLToPath(import.meta.url)),clock:()=>now});await new Promise(r=>server.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+server.address().port;
 async function post(path,data,origin=base){return fetch(base+path,{method:'POST',headers:{'Content-Type':'application/json','Origin':origin},body:JSON.stringify(data)})}
 try{let r=await post('/api/checkout',{price:1,currency:'CHF'});assert.equal(r.status,503);assert.equal((await r.json()).paymentsEnabled,false);
 r=await post('/api/license/redeem',{code:secret.code},'https://evil.invalid');assert.equal(r.status,403);
 r=await post('/api/license/redeem',{code:'fake'});assert.equal(r.status,403);
 r=await post('/api/license/redeem',{code:secret.code});assert.equal(r.status,200);const recovered=(await r.json()).token;assert.equal(checkToken(state,recovered,now).sub,secret.id);
 r=await post('/api/license/refresh',{token:recovered});assert.equal(r.status,200);
 assert.equal((await fetch(base+'/sales-backend.mjs')).status,404);
 const html=await (await fetch(base+'/')).text();assert(html.includes('"mode":"staging"'));assert(html.includes('rr-sale-config'));
 assert(revokeTest(state,secret.id));assert.equal(checkToken(state,recovered,now),null);assert.equal((await post('/api/license/refresh',{token:recovered})).status,403);assert.equal((await post('/api/license/redeem',{code:secret.code})).status,403);
 // Test licence state is persistent across restart without secrets in the repo.
 const other=issueTest(state);state.close();const reopened=initState(tmp);assert(redeem(reopened,other.code,now));assert.equal(redeem(reopened,secret.code,now),null);reopened.close();
 }finally{await new Promise(r=>server.close(r));rmSync(tmp,{recursive:true,force:true})}
});
