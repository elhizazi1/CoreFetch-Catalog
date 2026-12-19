import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {generateKeyPairSync,verify} from 'node:crypto';
import {createPanel} from './corefetch-panel.mjs';

const origin='https://corefetch.siwane.workers.dev';
const root='/panelads';
const pkg='org.example.app';
const one=[{package:pkg, repo:'dev/app',name:'<script>bad</script>',ads:[
  {position:'top',image_url:'https://assets.example/a.png',target_url:'https://example.org/first'}
]}];
function fixture() {
 const sqlite=new DatabaseSync(':memory:');
 sqlite.exec(readFileSync(new URL('./moderation.sql',import.meta.url),'utf8'));
 const d1={prepare(sql){return {bind(...p){const stmt=sqlite.prepare(sql); return {
   async all(){return {results:stmt.all(...p)};},async first(){return stmt.get(...p);},async run(){return stmt.run(...p);}
 }}}},async batch(commands){sqlite.exec('BEGIN');try{for(const c of commands)await c.run();sqlite.exec('COMMIT');}catch(e){sqlite.exec('ROLLBACK');throw e;}}};
 return {d1,sqlite};
}
const request=(path,init)=>new Request(origin+path,init);
function formRequest(path,cookie,params,from=origin) {
 return request(path,{method:'POST',headers:{Cookie:cookie,Origin:from},body:new URLSearchParams(params)});
}
async function login(panel,env) {
 const start=await panel(request(root+'/login'),env);
 assert.equal(start.status,303);
 const state=new URL(start.headers.get('Location')).searchParams.get('state');
 const flow=start.headers.getSetCookie()[0].split(';')[0];
 const response=await panel(request(root+'/callback?state='+state+'&code=abc123',{headers:{Cookie:flow}}),env);
 assert.equal(response.status,303);
 return response.headers.getSetCookie().find(c=>c.startsWith('__Host-cf-ads-session=')).split(';')[0];
}
const gh=(url,id=42)=>url.endsWith('/access_token')?Response.json({access_token:'token123'}):
  Response.json({id,login:'elhizazi1',type:'User'});
const envFor=d1=>({ADS_DB:d1,PANEL_GITHUB_CLIENT_ID:'test-id',PANEL_GITHUB_CLIENT_SECRET:'test-secret',ADMIN_GITHUB_ID:'42'});

test('pending content is private, only an admin can approve and changing content removes approval',async()=>{
 const {d1}=fixture();const env=envFor(d1);
 const panel=createPanel({rows:one,fetcher:async url=>gh(String(url))});
 const path='/api/ads?package='+pkg;
 assert.deepEqual(await (await panel(request(path),env)).json(),{ads:[]});
 assert.equal((await panel(formRequest(root+'/decision','',{decision:'approved'}),env)).status,401);
 const cookie=await login(panel,env);
 let html=await (await panel(request(root,{headers:{Cookie:cookie}}),env)).text();
 assert.match(html,/&lt;script&gt;bad/); assert.doesNotMatch(html,/<script>/);
 const key=html.match(/name="key" value="([A-Za-z0-9_-]+)"/)[1];
 const csrf=html.match(/name="csrf" value="([A-Za-z0-9_-]+)"/)[1];
 let otherCookie=await login(panel,env);
 assert.equal((await panel(formRequest(root+'/decision',cookie,{key,decision:'approved'},'null'),env)).status,403);
 assert.equal((await panel(formRequest(root+'/decision',otherCookie,{key,csrf,decision:'approved'},'null'),env)).status,403);
 const crossSite=formRequest(root+'/decision',cookie,{key,csrf,decision:'approved'},'null');
 crossSite.headers.set('Sec-Fetch-Site','cross-site');
 assert.equal((await panel(crossSite,env)).status,403);
 assert.equal((await panel(formRequest(root+'/decision',cookie,{key,csrf,decision:'approved'},'https://example.org'),env)).status,403);
 const approval=await panel(formRequest(root+'/decision',cookie,{key,csrf,decision:'approved'},'null'),env);
 assert.equal(approval.status,303);
 assert.equal(approval.headers.get('Location'),root+'?saved='+key+'#ad-'+key);
 const approvedPage=await panel(request(approval.headers.get('Location'),{headers:{Cookie:cookie}}),env);
 const approvedHtml=await approvedPage.text();
 assert.match(approvedHtml,new RegExp('id="ad-'+key+'"'));
 assert.match(approvedHtml,/تم قبول الإعلان/);
 assert.match(approvedHtml,/href="\/panelads" aria-current="page"/);
 const publishedOnly=await (await panel(request(root+'?state=approved',{headers:{Cookie:cookie}}),env)).text();
 assert.match(publishedOnly,/href="\/panelads\?state=approved" aria-current="page"/);
 assert.match(publishedOnly,/id="ad-/);
 const pendingOnly=await (await panel(request(root+'?state=pending',{headers:{Cookie:cookie}}),env)).text();
 assert.doesNotMatch(pendingOnly,/id="ad-/);
 assert.match(pendingOnly,/لا توجد إعلانات في هذه الحالة/);
 assert.match(approvedHtml,/value="approved" disabled/);
 assert.match(approvedHtml,/<form[^>]*data-review-form\b[^>]*>[\s\S]*data-save-status><\/small>[\s\S]*<\/form>/);
 assert.match(approvedHtml,/<link rel="stylesheet" href="\/panelads\/assets\/panel.css">/);
 assert.match(approvedHtml,/<script defer src="\/panelads\/assets\/panel.js"><\/script>/);
 assert.match(approvedHtml,/<script src="\/panelads\/assets\/theme.js"><\/script>/);
 assert.doesNotMatch(approvedHtml,/<style\b|<script(?![^>]*src=)| style=/i);
 assert.match(approvedPage.headers.get('Content-Security-Policy'),/script-src 'self'/);
 assert.doesNotMatch(approvedPage.headers.get('Content-Security-Policy'),/unsafe-inline/);
 for(const [file,type,expected] of [
   ['panel.css','text/css',/color-scheme/],
   ['panel.js','text/javascript',/data-review-form/],
   ['theme.js','text/javascript',/cf-panel-theme/]
 ]){
   const asset=await panel(request(root+'/assets/'+file),{});
   assert.equal(asset.status,200);
   assert.equal(asset.headers.get('Content-Type'),type+'; charset=utf-8');
   assert.equal(asset.headers.get('X-Content-Type-Options'),'nosniff');
   assert.match(await asset.text(),expected);
 }
 assert.deepEqual(await (await panel(request(path),env)).json(),{ads:one[0].ads});
 const edit=structuredClone(one);edit[0].ads[0].target_url='https://example.org/changed';
 assert.deepEqual(await (await createPanel({rows:edit})(request(path),env)).json(),{ads:[]});
 const reject=await panel(formRequest(root+'/decision',cookie,{key,csrf,decision:'rejected'}),env);
 assert.equal(reject.status,303);
 assert.equal(reject.headers.get('Location'),root+'?saved='+key+'#ad-'+key);
 const rejectedHtml=await (await panel(request(reject.headers.get('Location'),{headers:{Cookie:cookie}}),env)).text();
 assert.match(rejectedHtml,/تم حفظ القرار. لن يُعرض هذا الإعلان/);
 assert.match(rejectedHtml,/value="rejected" disabled/);
 assert.deepEqual(await (await panel(request(path),env)).json(),{ads:[]});
});
test('OAuth denies a different numeric identity and does not use a redirect',async()=>{
 const {d1}=fixture();const env=envFor(d1);
 const panel=createPanel({rows:one,fetcher:async (url,init)=>{assert.equal(init.redirect,'manual');return gh(String(url),43);}});
 const start=await panel(request(root+'/login'),env);
 const state=new URL(start.headers.get('Location')).searchParams.get('state');
 const flow=start.headers.getSetCookie()[0].split(';')[0];
 const bad=await panel(request(root+'/callback?state=bad&code=abc',{headers:{Cookie:flow}}),env);
 assert.equal(bad.status,400);
 const wrong=await panel(request(root+'/callback?state='+state+'&code=abc',{headers:{Cookie:flow}}),env);
 assert.equal(wrong.status,403);
 assert.equal(wrong.headers.getSetCookie().length,0);
});
test('FireStore ban list and unban use a rules-scoped ID token and an update precondition',async()=>{
 const {d1}=fixture();const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
 const env={...envFor(d1),FIREBASE_PROJECT_ID:'fixture-project',FIREBASE_WEB_API_KEY:'fixture_web_api_key',
  FIREBASE_CLIENT_EMAIL:'test@fixture-project.iam.gserviceaccount.com',FIREBASE_PRIVATE_KEY:privateKey.export({type:'pkcs8',format:'pem'})};
 let writes=0, reads=0, wrongUser=false, upstreamError=false;
 const jwtPart=value=>Buffer.from(JSON.stringify(value)).toString('base64url');
 const idTokenFor=sub=>jwtPart({alg:'RS256'})+'.'+jwtPart({
   sub,aud:'fixture-project',iss:'https://securetoken.google.com/fixture-project'
 })+'.fixture';
 const idToken=idTokenFor('gh_elhizazi1');
 const collection='https://firestore.googleapis.com/v1/projects/fixture-project/databases/(default)/documents/banned_apps';
 const date='2026-12-06T15:00:00Z';
 const doc='cf1~6465762f617070';
 const panel=createPanel({rows:one,fetcher:async (input,init)=>{
   const url=String(input);
   if(url.startsWith('https://github.com/')||url==='https://api.github.com/user')return gh(url);
   if(url.startsWith('https://identitytoolkit.googleapis.com/')){
     const [head,claims,sig]=JSON.parse(init.body).token.split('.');
     assert.equal(JSON.parse(Buffer.from(claims,'base64url').toString()).uid,'gh_elhizazi1');
     assert.equal(verify('RSA-SHA256',Buffer.from(head+'.'+claims),publicKey,Buffer.from(sig,'base64url')),true);
     if(upstreamError)return Response.json({error:'private-upstream-body'},{status:403});
     return Response.json({idToken:wrongUser?idTokenFor('different-user'):idToken,refreshToken:'fixture-refresh',expiresIn:'3600'});
   }
   assert.equal(init.headers.Authorization,'Bearer '+idToken);
   if(init.method==='DELETE'){
     writes++;
     assert.equal(url.split('?')[0],collection+'/'+doc);
     assert.equal(new URL(url).searchParams.get('currentDocument.updateTime'),date);
     return new Response(null,{status:204});
   }
   reads++;
   assert.ok([collection+'?pageSize=20',collection+'?pageSize=20&pageToken=cursor-fixture'].includes(url));
   return Response.json({documents:[{name:'projects/fixture-project/databases/(default)/documents/banned_apps/'+doc,
     updateTime:date,fields:{appId:{stringValue:'dev/app'},reason:{stringValue:'test'}}}],nextPageToken:'cursor-fixture'});
 }});
 const cookie=await login(panel,env);
 const list=await panel(request(root+'/bans',{headers:{Cookie:cookie}}),env);
 assert.equal(list.status,200);const banHtml=await list.text();assert.match(banHtml,/dev\/app/);
 assert.match(banHtml,/href="\/panelads\/bans" aria-current="page"/);
 assert.match(banHtml,/data-confirm="هل تريد رفع الحظر عن هذا التطبيق؟"/);
 const csrf=banHtml.match(/name="csrf" value="([A-Za-z0-9_-]+)"/)[1];
 assert.equal((await panel(formRequest(root+'/unban',cookie,{id:'../ratings',version:date,csrf}),env)).status,400);
 assert.equal((await panel(formRequest(root+'/unban',cookie,{id:doc,version:date,csrf}),env)).status,303);
 assert.equal(writes,1);
 wrongUser=true;
 let fail=await panel(request(root+'/bans',{headers:{Cookie:cookie}}),env);
 assert.equal(fail.status,503);assert.match(await fail.text(),/FB-AUTH-IDENTITY/);
 assert.equal(reads,1);
 wrongUser=false;
 const second=await panel(request(root+'/bans?page=cursor-fixture&lang=en',{headers:{Cookie:cookie}}),env);
 assert.equal(second.status,200);
 const page2=await second.text();
 assert.match(page2,/href="\/panelads\/bans">Previous<\/a>/);
 assert.match(page2,/Reason for ban/);
 assert.match(page2,/Remove the ban for this app/);
 upstreamError=true;
 fail=await panel(request(root+'/bans',{headers:{Cookie:cookie}}),env);
 assert.equal(fail.status,503);
 const diagnostic=await fail.text();
 assert.match(diagnostic,/FB-AUTH-HTTP-403/);
 assert.doesNotMatch(diagnostic,/private-upstream-body|fixture_web_api_key/);
 const publicPage=await panel(request(root+'/bans'),env);
 assert.doesNotMatch(await publicPage.text(),/FB-AUTH-HTTP-403/);
});

test('large ads list is paged; search crosses page boundaries; English and RTL are explicit',async()=>{
 const {d1}=fixture(), env=envFor(d1);
 const rows=Array.from({length:101},(_,i)=>({package:'org.example.demo'+i,repo:'dev/demo'+i,name:'Review '+i,
   ads:[{position:'top',image_url:'https://example.org/'+i+'.png',target_url:'https://example.org/demo'}]}));
 const panel=createPanel({rows,fetcher:async url=>gh(String(url))});
 const cookie=await login(panel,env);
 const load=path=>panel(request(path,{headers:{Cookie:cookie}}),env);
 const first=await (await load(root)).text();
 assert.match(first,/<html lang="ar" dir="rtl">/);
 assert.equal((first.match(/<article /g)||[]).length,20);
 assert.match(first,/20<\/bdi> من <bdi>101<\/bdi>/);
 assert.match(first,/href="\/panelads\?page=2"/);
 const page2=await (await load(root+'?page=2')).text();
 assert.match(page2,/>Review 20<\/h2>/);
 assert.doesNotMatch(page2,/>Review 0<\/h2>/);
 const english=await load(root+'?q=org.example.demo100&lang=en');
 assert.equal(english.headers.get('content-language'),'en');
 assert.match(english.headers.get('set-cookie'),/__Host-cf-panel-lang=en/);
 const html=await english.text();
 assert.match(html,/<html lang="en" dir="ltr">/);
 assert.match(html,/Search by name or package/);
 assert.match(html,/Review 100/);
 assert.equal((html.match(/<article /g)||[]).length,1);
 assert.match(html,/class="toolbar-controls"/);
 assert.match(html,/for="theme-choice"/);
 assert.match(html,/class="tool locale"[^>]*aria-label="Language: العربية"/);
 assert.match(html,/<option value="system">System<\/option>/);
 assert.match(html,/<option value="light">Light<\/option>/);
 assert.match(html,/<option value="dark">Dark<\/option>/);
 const persisted=await panel(request(root,{headers:{Cookie:cookie+'; __Host-cf-panel-lang=en'}}),env);
 assert.equal(persisted.headers.get('content-language'),'en');
});

test('a separately named Worker may serve the panel only when PANEL_ORIGIN names it exactly', async () => {
  const panel = createPanel();
  const base = {PANEL_GITHUB_CLIENT_ID: 'id', PANEL_GITHUB_CLIENT_SECRET: 'secret', ADMIN_GITHUB_ID: '1', ADS_DB: new DatabaseSync(':memory:')};
  const own = await panel(new Request('https://corefetch-catalog.siwane.workers.dev/panelads/login'),
    {...base, PANEL_ORIGIN: 'https://corefetch-catalog.siwane.workers.dev'});
  assert.notEqual(own.status, 404);
  const other = await panel(new Request('https://evil.example/panelads/login'), {...base, PANEL_ORIGIN: 'https://evil.example'});
  assert.equal(other.status, 404);
});
