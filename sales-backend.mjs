// Regenwaldreisen staging licence server. No payment provider, live checkout or
// real fulfilment. Node 24+, SQLite. Do not serve this file via GitHub Pages.
import {createServer} from 'node:http';
import {DatabaseSync} from 'node:sqlite';
import {createHash,generateKeyPairSync,createPrivateKey,createPublicKey,randomBytes,sign,verify} from 'node:crypto';
import {readFileSync,mkdirSync,writeFileSync,existsSync,statSync} from 'node:fs';
import {resolve,join,basename,extname} from 'node:path';
import {pathToFileURL} from 'node:url';
export const OFFER=Object.freeze({basic:{minor:0},plus:{kind:'one-time',prices:{CHF:1990,EUR:1990}}});
export const PAYMENTS_ENABLED=false;
const days=30, seconds=86400;
const base64url=b=>Buffer.from(b).toString('base64url'), sha=s=>createHash('sha256').update(s).digest('hex');
const validCode=s=>typeof s==='string'&&/^RRTEST-[A-Za-z0-9_-]{43}$/.test(s);
const validID=s=>typeof s==='string'&&/^[A-Za-z0-9_-]{22}$/.test(s);
export function initState(dir){
 mkdirSync(dir,{recursive:true,mode:0o700});const keyPath=join(dir,'stage-signing-key.pem');
 if(!existsSync(keyPath)){const pair=generateKeyPairSync('ec',{namedCurve:'prime256v1'});writeFileSync(keyPath,pair.privateKey.export({type:'pkcs8',format:'pem'}),{mode:0o600,flag:'wx'});}
 const key=createPrivateKey(readFileSync(keyPath)),pub=createPublicKey(key),db=new DatabaseSync(join(dir,'licences.sqlite'));
 db.exec("PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS test_licences(id TEXT PRIMARY KEY, code_hash TEXT NOT NULL UNIQUE, created INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0);");
 return {key,pub,publicKey:pub.export({format:'jwk'}),db,close:()=>db.close()};
}
export function issueTest(state,now=Date.now()){
 const code='RRTEST-'+randomBytes(32).toString('base64url'),id=randomBytes(16).toString('base64url');
 state.db.prepare('INSERT INTO test_licences (id,code_hash,created) VALUES(?,?,?)').run(id,sha(code),Math.floor(now/1000));return {id,code};
}
export function revokeTest(state,id){if(!validID(id))return false;return state.db.prepare('UPDATE test_licences SET revoked=1 WHERE id=?').run(id).changes===1}
function active(state,id){return !!state.db.prepare('SELECT id FROM test_licences WHERE id=? AND revoked=0').get(id)}
export function makeToken(state,id,now=Date.now()){
 if(!active(state,id))return null;const iat=Math.floor(now/1000);
 const payload={iss:'regenwaldreisen-stage',aud:'reise-app',kind:'test',sub:id,iat,exp:iat+days*seconds};
 const encoded=base64url(JSON.stringify(payload)),sig=sign('sha256',Buffer.from(encoded),{key:state.key,dsaEncoding:'ieee-p1363'});return encoded+'.'+base64url(sig);
}
export function checkToken(state,token,now=Date.now()){
 if(typeof token!=='string'||token.length>4096)return null;const p=token.split('.');
 if(p.length!==2||!p.every(s=>/^[A-Za-z0-9_-]+$/.test(s)))return null;
 try{if(!verify('sha256',Buffer.from(p[0]),{key:state.pub,dsaEncoding:'ieee-p1363'},Buffer.from(p[1],'base64url')))return null;const c=JSON.parse(Buffer.from(p[0],'base64url').toString('utf8')),ts=Math.floor(now/1000);
 if(c.iss!=='regenwaldreisen-stage'||c.aud!=='reise-app'||c.kind!=='test'||!validID(c.sub)||!Number.isSafeInteger(c.iat)||!Number.isSafeInteger(c.exp)||c.iat>ts+60||c.exp<=ts||c.exp-c.iat!==days*seconds||!active(state,c.sub))return null;return c}catch{return null}
}
export function redeem(state,code,now=Date.now()){
 if(!validCode(code))return null;const row=state.db.prepare('SELECT id FROM test_licences WHERE code_hash=? AND revoked=0').get(sha(code));return row?makeToken(state,row.id,now):null;
}
function json(res,status,payload){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'});res.end(JSON.stringify(payload))}
async function body(req){if(!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))throw Error('format');let n=0;const chunks=[];for await(const c of req){n+=c.length;if(n>8192)throw Error('size');chunks.push(c)}const raw=JSON.parse(Buffer.concat(chunks).toString());if(!raw||typeof raw!=='object'||Array.isArray(raw))throw Error('format');return raw}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.png':'image/png','.webp':'image/webp','.webmanifest':'application/manifest+json'};
const assetAllowed=n=>/^(?:app\.js|style\.css|sw\.js|manifest\.webmanifest|[a-zA-Z0-9-]+\.(?:png|webp))$/.test(n);
export function createStageServer({state,site,clock=Date.now,allowOrigin=null}){
 // A fixed configured origin is required behind a reverse proxy. For local tests
 // the HTTP Host is checked exactly against the browser Origin. No CORS.
 const attempts=new Map();
 return createServer(async(req,res)=>{
 try{
 const u=new URL(req.url,'http://localhost'),path=u.pathname,origin=req.headers.origin;
 if(path.startsWith('/api/')){
 if(req.method!=='POST')return json(res,405,{error:'method'});
 if(!origin||origin!==(allowOrigin||'http://'+req.headers.host))return json(res,403,{error:'origin'});
 if(path==='/api/checkout')return json(res,503,{error:'payments_disabled',paymentsEnabled:PAYMENTS_ENABLED});
 if(path!=='/api/license/redeem'&&path!=='/api/license/refresh')return json(res,404,{error:'not_found'});
 const ip=req.socket.remoteAddress||'unknown',t=clock(),old=attempts.get(ip)||{start:t,count:0},a=t-old.start>=60000?{start:t,count:0}:old;
 if(a.count>=20)return json(res,429,{error:'rate_limited'});a.count++;attempts.set(ip,a);
 if(attempts.size>10000)for(const [k,v] of attempts)if(t-v.start>60000)attempts.delete(k);
 let data;try{data=await body(req)}catch{return json(res,400,{error:'bad_request'})}
 let token;if(path.endsWith('/redeem'))token=redeem(state,data.code,t);else{const c=checkToken(state,data.token,t);token=c?makeToken(state,c.sub,t):null}
 return token?json(res,200,{token,mode:'staging'}):json(res,403,{error:'invalid_or_revoked_test_licence'});
 }
 if(req.method!=='GET'&&req.method!=='HEAD')return json(res,405,{error:'method'});
 let filename=path==='/'||path==='/index.html'?'index.html':path.slice(1);if(filename!=='index.html'&&!assetAllowed(filename))return json(res,404,{error:'not_found'});
 const file=join(site,filename);if(!existsSync(file)||!statSync(file).isFile())return json(res,404,{error:'not_found'});
 let data=readFileSync(file);if(filename==='index.html'){const template=data.toString('utf8');const marker='<!-- rr-sale-config: injected only by the local staging server -->';if(!template.includes(marker))return json(res,503,{error:'incompatible_build'});data=Buffer.from(template.replace(marker,'<script id="rr-sale-config" type="application/json">'+JSON.stringify({mode:'staging',publicKey:state.publicKey}).replace(/</g,'\\u003c')+'</script>'))}
 const headers={'Content-Type':mime[extname(filename)]||'application/octet-stream','X-Content-Type-Options':'nosniff','Referrer-Policy':'strict-origin-when-cross-origin','Cache-Control':'no-cache','X-Frame-Options':'DENY','Permissions-Policy':'camera=(), microphone=(), geolocation=(self)'};
 res.writeHead(200,headers);res.end(req.method==='HEAD'?undefined:data);
 }catch{return json(res,500,{error:'server_error'})}
 });
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){
 const cmd=process.argv[2]||'serve',state=initState(resolve(process.env.RR_STAGE_DATA||'.rr-stage-data'));
 if(cmd==='issue-test'){console.log(JSON.stringify(issueTest(state)));state.close()}
 else if(cmd==='revoke-test'){console.log(revokeTest(state,process.argv[3])?'Testlizenz gesperrt.':'Unbekannte Testlizenz.');state.close()}
 else if(cmd==='serve'){
  const server=createStageServer({state,site:resolve(process.env.RR_STAGE_SITE||'.'),allowOrigin:process.env.RR_STAGE_ORIGIN||null});
  // Loopback only. No public deployment until hosting, origin, HTTPS, proxy
  // rate limits, security review and explicit release are approved.
  const port=Number(process.env.RR_STAGE_PORT||8787);server.listen(port,'127.0.0.1',()=>console.log('Regenwaldreisen staging: http://127.0.0.1:'+port+' (payments disabled)'));
 }else{state.close();console.error('Use serve, issue-test or revoke-test');process.exitCode=1}
}
