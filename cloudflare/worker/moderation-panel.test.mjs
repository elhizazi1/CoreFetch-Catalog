import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {createPanel} from './corefetch-panel.mjs';


const origin='https://corefetch.siwane.workers.dev', base='/panelads';
const req=(path,headers,body)=>new Request(origin+path,body?{method:'POST',headers:{Origin:origin,...headers},body:new URLSearchParams(body)}:{headers});
function fixture(){
 const db=new DatabaseSync(':memory:');
 db.exec(readFileSync(new URL('./moderation.sql',import.meta.url),'utf8'));
 db.prepare('INSERT INTO admin_review_snapshot(id,updated_at,payload) VALUES(1,?,?)').run(Date.now(),JSON.stringify([{comment:{id:50,body:'<script>x</script>',user:{login:'subject'}},appTitle:'Example'}]));
 const adapter={prepare(sql){const stmt=db.prepare(sql);let p=[];return {bind(...args){p=args;return this;},
   async all(){return {results:stmt.all(...p)}},async first(){return stmt.get(...p)},async run(){return stmt.run(...p)}
 }},async batch(commands){for(const c of commands)await c.run()}};
 return {ADS_DB:adapter,ADMIN_GITHUB_ID:'42',COREFETCH_MODERATION_ENABLED:'true',PANEL_GITHUB_CLIENT_ID:'id',PANEL_GITHUB_CLIENT_SECRET:'secret'};
}
function panelFor(id){
 return createPanel({rows:[],fetcher:async url=>url.endsWith('/access_token')?Response.json({access_token:'token'}):
   Response.json(url.endsWith('/users/moderator')?{id:43,login:'moderator',type:'User'}:{id,login:id===42?'elhizazi1':'moderator',type:'User'})});
}
async function signIn(panel,env,location){
 const r=await panel(req(base+'/login'),env);
 const state=new URL(r.headers.get('Location')).searchParams.get('state');
 const flow=r.headers.getSetCookie()[0].split(';')[0];
 const login=await panel(req(base+'/callback?state='+state+'&code=abc',{Cookie:flow}),env);
 assert.equal(login.status,303);
 assert.equal(login.headers.get('Location'),location);
 return {Cookie:login.headers.getSetCookie().find(c=>c.startsWith('__Host-cf-ads-session=')).split(';')[0]};
}
function csrf(h){return h.match(/name="csrf" value="([A-Za-z0-9_-]+)"/)[1]}
test('manager grant, per-action controls, CSRF and active-session revocation',async()=>{
 const env=fixture(), owner=panelFor(42), mod=panelFor(43);
 const oh=await signIn(owner,env,base);
 const managers=await (await owner(req(base+'/managers?lang=en',oh),env)).text();
 assert.match(managers,/Add a manager/);
 const grant=await owner(req(base+'/managers/action',oh,{csrf:csrf(managers),action:'grant',login:'moderator',permission:'comments.hide'}),env);
 assert.equal(grant.status,303);
 const mh=await signIn(mod,env,base+'/comments');
 const html=await (await mod(req(base+'/comments?lang=en',mh),env)).text();
 assert.match(html,/Hide comment/);
 assert.match(html,/&lt;script&gt;x&lt;\/script&gt;/);
 assert.doesNotMatch(html,/Delete permanently|Manager administration|href="\/panelads\/managers"/);
 assert.equal((await mod(req(base+'/managers',mh),env)).status,403);
 assert.equal((await mod(req(base+'/bans',mh),env)).status,403);
 assert.equal((await mod(req(base+'/comments/action',mh,{action:'hide',commentId:'50'}),env)).status,403);
 assert.equal((await mod(req(base+'/comments/action',mh,{csrf:csrf(html),action:'delete',commentId:'50'}),env)).status,403);
 const hide=await mod(req(base+'/comments/action',mh,{csrf:csrf(html),action:'hide',commentId:'50'}),env);
 assert.equal(hide.status,303);
 assert.match(hide.headers.get('Location'),/saved=1.*#comment-50$/);
 const hidden=await env.ADS_DB.prepare('SELECT state FROM moderated_comments WHERE comment_id=?').bind(50).first();
 assert.equal(hidden.state,'hidden');
 assert.equal((await owner(req(base+'/managers/action',oh,{csrf:csrf(managers),action:'revoke',githubId:'43'}),env)).status,303);
 assert.equal((await mod(req(base+'/comments/action',mh,{csrf:csrf(html),action:'hide',commentId:'50'}),env)).status,401);
});

test('enumeration and admin links are disabled during staged rollout',async()=>{
 const env=fixture(),owner=panelFor(42);
 delete env.COREFETCH_MODERATION_ENABLED;
 const oh=await signIn(owner,env,base);
 const page=await (await owner(req(base,oh),env)).text();
 assert.doesNotMatch(page,/href="\/panelads\/(comments|managers)"/);
 assert.equal((await owner(req(base+'/comments',oh),env)).status,404);
});

test('owner can load comments without Firebase; bans error keeps navigation',async()=>{
 const env=fixture(), owner=panelFor(42);
 const session=await signIn(owner,env,base);
 const comments=await owner(req(base+'/comments?lang=en',session),env);
 assert.equal(comments.status,200);
 assert.match(await comments.text(),/Hide comment/);
 const bans=await owner(req(base+'/comments?lang=en&view=banned',session),env);
 assert.equal(bans.status,503);
 assert.match(await bans.text(),/href="\/panelads\/managers"/);
});
test('custom domain routes entry only, without forwarding OAuth parameters or cookies',async()=>{
 const panel=panelFor(42),env=fixture();
 const vanity='https://corefetch.siwane.xyz'+base;
 const entry=await panel(new Request(vanity+'?lang=ar&code=not-forwarded'),env);
 assert.equal(entry.status,302);
 assert.equal(entry.headers.get('Location'),origin+base+'?lang=ar');
 assert.equal(entry.headers.get('Set-Cookie'),null);
 assert.equal((await panel(new Request(vanity+'/callback?code=x'),env)).status,404);
 assert.equal((await panel(new Request(vanity+'/decision',{method:'POST'}),env)).status,404);
});

test('public fallback uses absolute trusted assets and login; preview authenticates all admin views',async()=>{
 const env=fixture(),owner=panelFor(42);
 const entry=await owner(req(base),env);
 const publicHtml=await entry.text();
 assert.match(publicHtml,/href="https:\/\/corefetch\.siwane\.workers\.dev\/panelads\/assets\/panel\.css"/);
 assert.match(publicHtml,/href="https:\/\/corefetch\.siwane\.workers\.dev\/panelads\/login"/);
 assert.match(entry.headers.get('Content-Security-Policy'),/style-src 'self' https:\/\/corefetch\.siwane\.workers\.dev/);
 assert.match(entry.headers.get('Content-Security-Policy'),/form-action 'self'/);
 const h=await signIn(owner,env,base);
 const managers=await owner(req(base+'/managers',h),env);
 const comments=await owner(req(base+'/comments',h),env);
 const mh=await managers.text(),ch=await comments.text();
 assert.equal(managers.status,200);assert.equal(comments.status,200);
 assert.match(mh,/class="permission-grid"/);
 assert.match(ch,/Example/);

});

test('custom host completes GitHub OAuth and keeps owner controls and cookies on the same host', async()=>{
 const vanity='https://corefetch.siwane.xyz', callback=vanity+base+'/callback';
 const env={...fixture(),PANEL_ORIGIN:vanity};
 const calls=[];
 const panel=createPanel({rows:[],fetcher:async (url,opts)=>{
   calls.push(url);
   if(url==='https://github.com/login/oauth/access_token'){
     assert.equal(opts.body.get('redirect_uri'),callback);
     assert.match(opts.body.get('code_verifier'),/^[A-Za-z0-9_-]{43}$/);
     return Response.json({access_token:'token'});
   }
   assert.equal(url,'https://api.github.com/user');
   return Response.json({id:42,login:'elhizazi1',type:'User'});
 }});
 const cReq=(path,opts)=>new Request(new URL(path,vanity),opts);
 const landing=await panel(cReq(base+'?lang=en'),env);
 assert.equal(landing.status,200);
 assert.match(await landing.text(),/href="\/panelads\/login"/);
 assert.doesNotMatch(landing.headers.get('Content-Security-Policy'),/workers\.dev/);
 const style=await panel(cReq(base+'/assets/panel.css'),env);
 assert.equal(style.status,200);
 const begin=await panel(cReq(base+'/login'),env);
 assert.equal(begin.status,200);
 assert.equal(begin.headers.get('Location'),null);
 assert.equal(begin.headers.get('Cache-Control'),'no-store');
 assert.equal(begin.headers.get('Referrer-Policy'),'no-referrer');
 const handoff=await begin.text();
 assert.match(handoff,/class="handoff-card"/);
 assert.match(handoff,/href="\/panelads\/assets\/panel\.css"/);
 assert.match(handoff,/src="\/panelads\/assets\/theme\.js"/);
 assert.match(handoff,/src="\/panelads\/assets\/oauth-handoff\.js"/);
 assert.doesNotMatch(handoff,/<form|\/session|name="password"|client_secret|code_verifier/);
 const href=handoff.match(/id="oauth-continue" href="([^"]+)"/)[1].replaceAll('&amp;','&');
 const auth=new URL(href);
 const script=await panel(cReq(base+'/assets/oauth-handoff.js'),env);
 assert.equal(script.status,200);
 assert.match(await script.text(),/location\.replace\(link\.href\)/);
 assert.equal(auth.origin,'https://github.com');
 assert.equal(auth.searchParams.get('redirect_uri'),callback);
 const validFlow=begin.headers.getSetCookie()[0];
 assert.match(validFlow,/; Path=\/; Secure; HttpOnly; SameSite=Lax;/);
 assert.doesNotMatch(validFlow,/Domain=/i);
 const code='?code=abc&state='+auth.searchParams.get('state');
 const cookies={Cookie:validFlow.split(';')[0]};
 assert.equal((await panel(req(base+'/callback'+code,cookies),env)).status,404);
 assert.equal((await panel(cReq(base+'/callback?code=abc&state=invalid',{headers:cookies}),env)).status,400);
 assert.equal(calls.length,0);
 const finish=await panel(cReq(base+'/callback'+code,{headers:cookies}),env);
 assert.equal(finish.status,200);
 assert.equal(finish.headers.get('Location'),null);
 assert.equal(finish.headers.get('Cache-Control'),'no-store');
 const complete=await finish.text();
 assert.match(complete,/src="\/panelads\/assets\/oauth-handoff\.js"/);
 assert.match(complete,/id="oauth-continue" href="https:\/\/corefetch\.siwane\.xyz\/panelads"/);
 assert.doesNotMatch(complete,/[?&](?:code|state)=|access_token/);
 assert.equal(finish.headers.getSetCookie().some(x=>x.startsWith('__Host-cf-ads-flow=;')&&x.includes('Max-Age=0')),true);
 const session=finish.headers.getSetCookie().find(x=>x.startsWith('__Host-cf-ads-session='));
 assert.match(session,/; Path=\/; Secure; HttpOnly; SameSite=Lax;/);
 assert.doesNotMatch(session,/Domain=/i);
 const headers={Cookie:session.split(';')[0]};
 const home=await panel(cReq(base+'?lang=en',{headers}),env);
 const homeText=await home.text();
 assert.match(homeText,/href="\/panelads\/managers"/);
 assert.equal([...homeText.matchAll(/class="tab-icon"/g)].length,4);
 assert.match(homeText,/href="\/panelads" aria-current="page"/);
 const m=await panel(cReq(base+'/managers?lang=en',{headers}),env);
 assert.match(await m.text(),/Add a manager/);
 assert.equal((await panel(req(base+'/managers',headers),env)).status,404);
 assert.equal((await panel(req(base+'/managers',headers),{...env,PANEL_ORIGIN:origin})).status,200);
 assert.doesNotMatch(await (await panel(req(base+'/managers',headers),{...env,PANEL_ORIGIN:origin})).text(),/permission-grid/);
 const wrongHost=await panel(new Request('https://evil.example'+base+'/login',{headers:{'X-Forwarded-Host':'corefetch.siwane.xyz'}}),env);
 assert.equal(wrongHost.status,404);
 assert.equal((await panel(new Request('https://evil.example'+base+'/login'),{...env,PANEL_ORIGIN:'https://evil.example'})).status,404);
 const canonicalLanding=await panel(req(base+'?lang=en&code=private',headers),env);
 assert.equal(canonicalLanding.status,302);
 assert.equal(canonicalLanding.headers.get('Location'),vanity+base+'?lang=en');
 assert.equal(canonicalLanding.headers.get('Set-Cookie'),null);
 const loggedOut=await panel(cReq(base+'/logout',{method:'POST',headers:{...headers,Origin:vanity},body:new URLSearchParams({csrf:csrf(homeText)})}),env);
 assert.equal(loggedOut.status,200);
 assert.equal(loggedOut.headers.get('Location'),null);
 assert.match(await loggedOut.text(),/id="oauth-continue" href="https:\/\/corefetch\.siwane\.xyz\/panelads"/);
 for(const name of ['session','flow'])assert.ok(loggedOut.headers.getSetCookie().some(x=>x.startsWith('__Host-cf-ads-'+name+'=;')&&x.includes('Max-Age=0')));
 const afterLogout=await panel(cReq(base,{headers}),env);
 assert.match(await afterLogout.text(),/href="\/panelads\/login"/);
});
