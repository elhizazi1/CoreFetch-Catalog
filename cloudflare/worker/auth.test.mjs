import {test,before} from 'node:test';
import assert from 'node:assert/strict';
import {generateKeyPairSync,verify} from 'node:crypto';
import {handleAuth} from './corefetch-auth.mjs';

const env={FIREBASE_CLIENT_EMAIL:'test@example.invalid', ADMIN_GITHUB_ID:'42',
  GITHUB_CLIENT_ID:'demo',GITHUB_CLIENT_SECRET:'mock', GITHUB_APP_CLIENT_ID:'demo2'};
let pub;
before(()=>{
 const k=generateKeyPairSync('rsa',{modulusLength:2048,publicKeyEncoding:{type:'spki',format:'pem'},privateKeyEncoding:{type:'pkcs8',format:'pem'}});
 pub=k.publicKey;
 env.FIREBASE_PRIVATE_KEY=k.privateKey.replaceAll('\n','\\n');
});
const req=(route,form)=>new Request('https://shop.example/api/auth/'+route,{method:'POST',body:new URLSearchParams(form)});
const github=(status,profile)=>async (url,options)=>{
 assert.equal(url,'https://api.github.com/user');assert.equal(options.redirect,'manual');assert.equal(options.headers.Authorization,'Bearer demo');
 return Response.json(profile,{status});
};
test('preserves legacy UID and signs for the same Firebase audience',async()=>{
 const out=await handleAuth(req('firebase-token',{github_token:'demo'}),env,{fetcher:github(200,{id:42,login:'Elhizazi1',type:'User'}),epoch:1796560000});
 assert.equal(out.status,200);assert.equal(out.headers.get('Cache-Control'),'no-store');
 const {uid,firebase_token}=await out.json();
 assert.equal(uid,'gh_elhizazi1');
 const [h,b,s]=firebase_token.split('.');
 assert(verify('RSA-SHA256',Buffer.from(h+'.'+b),pub,Buffer.from(s,'base64url')));
 const payload=JSON.parse(Buffer.from(b,'base64url'));
 assert.equal(payload.uid,uid);
 assert.equal(payload.claims.login,'Elhizazi1');
 assert.equal(payload.exp-payload.iat,3600);
 assert.equal(payload.aud,'https://identitytoolkit.googleapis.com/google.identity.identitytoolkit.v1.IdentityToolkit');
});
test('different numeric account cannot receive admin UID',async()=>{
 assert.equal((await handleAuth(req('firebase-token',{github_token:'demo'}),env,{fetcher:github(200,{id:49,login:'elhizazi1',type:'User'})})).status,403);
});
test('ordinary user retains the legacy UID; client UID ignored',async()=>{
 const r=await handleAuth(req('firebase-token',{github_token:'demo',uid:'gh_elhizazi1'}),env,{fetcher:github(200,{id:44,login:'Example-User',type:'User'})});
 assert.equal((await r.json()).uid,'gh_example-user');
});
test('invalid credentials and oversized form rejected',async()=>{
 assert.equal((await handleAuth(req('firebase-token',{github_token:'demo'}),env,{fetcher:github(401,{})})).status,401);
 assert.equal((await handleAuth(req('firebase-token',{github_token:'x'.repeat(20000)}),env)).status,400);
});
test('classic and PKCE OAuth retain Android callback and return GitHub token',async()=>{
 for(const route of ['oauth','oauth-v2']){
   const opt=route.endsWith('-v2');
   const q=await handleAuth(req(route,{code:'code',code_verifier:'A'.repeat(43),redirect_uri:'https://example.invalid'}),env,{fetcher:async(url,opts)=>{
     assert.equal(url,'https://github.com/login/oauth/access_token');
     assert.equal(new URLSearchParams(opts.body).get('redirect_uri'),'shizufetch://callback');
     assert.equal(new URLSearchParams(opts.body).has('code_verifier'),opt);
     assert.equal(new URLSearchParams(opts.body).get('client_id'),opt?'demo2':'demo');
     return Response.json({access_token:'mock-token',token_type:'bearer'});
   }});
   assert.equal((await q.json()).access_token,'mock-token');
 }
});

test('runtime fetch retains its global receiver and sends the documented form type',async()=>{
 const before=globalThis.fetch;
 globalThis.fetch=function(url,opts){
   assert.equal(this,globalThis);
   assert.equal(opts.headers['Content-Type'],'application/x-www-form-urlencoded');
   assert.equal(new URLSearchParams(opts.body).get('code'),'abc');
   return Promise.resolve(Response.json({access_token:'simulated'}));
 };
 try {assert.equal((await handleAuth(req('oauth',{code:'abc'}),env)).status,200);}
 finally {globalThis.fetch=before;}
});
test('OAuth diagnostic never echoes upstream error descriptions or secrets',async()=>{
 const r=await handleAuth(req('oauth',{code:'abc'}),env,{
   fetcher:async()=>Response.json({error:'incorrect_client_credentials',error_description:'must-not-leak'}, {status:401})
 });
 const j=await r.json();
 assert.equal(j.reason,'incorrect_client_credentials');
 assert.equal(JSON.stringify(j).includes('must-not-leak'),false);
});
test('classifies non-JSON upstream without logging response contents',async()=>{
 const r=await handleAuth(req('oauth',{code:'abc'}),env,{fetcher:async()=>new Response('<html>secret</html>')});
 assert.equal(r.status,502);
 assert.deepEqual(await r.json(),{error:'Authentication unavailable',reason:'github_non_json_response'});
});

test('rejects redirects without forwarding OAuth credentials',async()=>{
 const r=await handleAuth(req('oauth',{code:'abc'}),env,{fetcher:async(url,opts)=>{
   assert.equal(opts.redirect,'manual');
   return new Response(null,{status:302,headers:{Location:'https://untrusted.example'}});
 }});
 assert.equal(r.status,502);
 assert.equal((await r.json()).reason,'github_unexpected_redirect');
});
