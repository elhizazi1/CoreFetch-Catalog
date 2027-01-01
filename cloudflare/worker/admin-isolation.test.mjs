import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import publicWorker from './corefetch-worker.mjs';
import {createPanel,verifiedAdminOrigin as isolatedAdminOrigin} from './corefetch-panel.mjs';
const publicOrigin='https://corefetch.siwane.xyz',previousOrigin='https://corefetch.siwane.workers.dev';
const enabled={COREFETCH_ADMIN_ISOLATED:'true',COREFETCH_ADMIN_ORIGIN:isolatedAdminOrigin};
const call=(worker,origin,path,init,extra={})=>worker.fetch(new Request(origin+path,init),{...enabled,...extra});
test('public host and worker alias redirect only safe panel landing; other privileged routes deny',async()=>{
  for(const origin of [publicOrigin,previousOrigin]) {
    const r=await call(publicWorker,origin,'/panelads?lang=ar&redirect=https://evil.example');
    assert.equal(r.status,200);assert.equal(r.headers.get('Location'),null);const handoff=await r.text();assert.ok(handoff.includes(isolatedAdminOrigin+'/panelads?lang=ar'));assert.ok(!handoff.includes('evil.example'));
    assert.equal(r.headers.getSetCookie().length,3);assert.ok(r.headers.getSetCookie().every(x=>x.includes('Max-Age=0')));
    for(const path of ['/panelads/login','/panelads/callback?code=x','/panelads/bans','/panelads/comments','/panelads/managers','/panelads/assets/panel.js','/panelads/other']){
      assert.equal((await call(publicWorker,origin,path)).status,404);
    }
    for(const path of ['/panelads/logout','/panelads/decision','/panelads/comments/action','/panelads/managers/action']){
      assert.equal((await call(publicWorker,origin,path,{method:'POST',headers:{Cookie:'__Host-cf-ads-session=test'}})).status,404);
    }
  }
});
test('existing Worker origin serves panel without public-host cookie authentication',async()=>{
  const asset=await call(publicWorker,isolatedAdminOrigin,'/panelads/assets/panel.js');
  assert.equal(asset.status,200);assert.equal(asset.headers.get('Access-Control-Allow-Origin'),null);
  assert.equal((await call(publicWorker,isolatedAdminOrigin,'/panelads/unknown')).status,404);
  const fixture=await call(publicWorker,isolatedAdminOrigin,'/catalog.json',undefined,{ASSETS:{fetch:()=>new Response('fixture')}});
  assert.equal(await fixture.text(),'fixture');
});
test('public catalog and app API contract remain intact; browser moderation blocked',async()=>{
  const assets={fetch:()=>new Response('fixture')};
  assert.equal(await (await call(publicWorker,publicOrigin,'/catalog.json',undefined,{ASSETS:assets})).text(),'fixture');
  assert.deepEqual(await (await call(publicWorker,publicOrigin,'/api/ads?package=bad')).json(),{error:'invalid_package'});
  for(const path of ['/api/moderation/me','/api/moderation/comments','/api/moderation/action']){
    for(const headers of [{Origin:publicOrigin},{'Sec-Fetch-Site':'same-origin'},{Origin:isolatedAdminOrigin}]){
      const r=await call(publicWorker,publicOrigin,path,{headers});
      assert.equal(r.status,403);assert.equal(r.headers.get('Access-Control-Allow-Origin'),null);
    }
  }
  const native=await call(publicWorker,publicOrigin,'/api/moderation/me');
  assert.notEqual(native.status,403); // existing API continues to enforce bearer authentication
});
test('isolated OAuth and session namespace reject previous host cookies; CSRF requires same-origin',async()=>{
  const sqlite=new DatabaseSync(':memory:');sqlite.exec(readFileSync(new URL('./moderation.sql',import.meta.url),'utf8'));
  const d1={prepare(sql){return {bind(...p){const stmt=sqlite.prepare(sql);return {async all(){return {results:stmt.all(...p)}},async first(){return stmt.get(...p)},async run(){return stmt.run(...p)}}}}},async batch(cmds){for(const c of cmds)await c.run()}};
  const env={...enabled,ADS_DB:d1,PANEL_GITHUB_CLIENT_ID:'fixture-id',PANEL_GITHUB_CLIENT_SECRET:'fixture-secret',ADMIN_GITHUB_ID:'42'};
  const fetcher=async url=>String(url).endsWith('/access_token')?Response.json({access_token:'fixture-token'}):Response.json({id:42,login:'owner',type:'User'});
  const oldPanel=createPanel({matchOrigin:previousOrigin,fetcher,rows:[]});
  const newPanel=createPanel({matchOrigin:isolatedAdminOrigin,fetcher,rows:[]});
  async function login(panel,origin){
    const start=await panel(new Request(origin+'/panelads/login'),env);
    const link=new URL(start.headers.get('Location'));assert.equal(link.searchParams.get('redirect_uri'),origin+'/panelads/callback');
    const flow=start.headers.getSetCookie()[0].split(';')[0];
    const callback=await panel(new Request(origin+'/panelads/callback?code=fixture&state='+link.searchParams.get('state'),{headers:{Cookie:flow}}),env);
    assert.equal(callback.status,303);
    return callback.headers.getSetCookie().find(c=>c.startsWith('__Host-cf-ads-session=')).split(';')[0];
  }
  const legacy= {...env,COREFETCH_ADMIN_ISOLATED:'false'};
  const old=await login((req)=>oldPanel(req,legacy),previousOrigin),current=await login(newPanel,isolatedAdminOrigin);
  const html=cookie=>newPanel(new Request(isolatedAdminOrigin+'/panelads',{headers:{Cookie:cookie}}),env).then(r=>r.text());
  assert.doesNotMatch(await html(old),/name="csrf"/);
  const csrf=(await html(current)).match(/name="csrf" value="([^"]+)"/)[1];
  const logout=(origin,site,token=csrf)=>newPanel(new Request(isolatedAdminOrigin+'/panelads/logout',{method:'POST',headers:{Cookie:current,Origin:origin,'Sec-Fetch-Site':site},body:new URLSearchParams({csrf:token})}),env);
  assert.equal((await logout(publicOrigin,'same-site')).status,403);
  assert.equal((await logout('null','same-site')).status,403);
  assert.equal((await logout(isolatedAdminOrigin,'same-origin','invalid')).status,403);
  assert.equal((await logout('null','same-origin')).status,303);
  assert.doesNotMatch(await html(current),/name="csrf"/);
});
test('missing or untrusted configured admin origin disables all protected panel paths',async()=>{
  for(const value of [undefined,'https://evil.example','https://corefetch.siwane.workers.dev','https://corefetch-catalog.siwane.workers.dev/']){
    for(const origin of [publicOrigin,isolatedAdminOrigin]){
      for(const path of ['/panelads','/panelads/login','/panelads/assets/panel.js']){
        const r=await call(publicWorker,origin,path,undefined,{COREFETCH_ADMIN_ORIGIN:value});
        assert.equal(r.status,404);assert.equal(r.headers.get('Location'),null);
      }
    }
  }
});
