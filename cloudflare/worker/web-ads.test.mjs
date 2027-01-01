import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import worker from './corefetch-worker.mjs';
const root=new URL('../../site/',import.meta.url);
const publicOrigin='https://corefetch.siwane.xyz',adminOrigin='https://corefetch-catalog.siwane.workers.dev';
const env={COREFETCH_ADMIN_ISOLATED:'true',COREFETCH_ADMIN_ORIGIN:adminOrigin,COREFETCH_WEB_ADS_ENABLED:'true',COREFETCH_ADS_CONSENT_READY:'true',ASSETS:{fetch(req){
 const path=new URL(req.url).pathname;
 return new Response(readFileSync(new URL(path.startsWith('/details')?'details.html':'index.html',root)),{headers:{'Content-Type':'text/html; charset=utf-8'}});
}}};
test('exact two public pages use the two verified slots and fresh CSP nonce',async()=>{
 for(const [path,id] of [['/','5428029294'],['/details?id=test','2007659033']]){
   const r=await worker.fetch(new Request(publicOrigin+path),env),body=await r.text();
   assert.ok(body.includes('data-ad-slot="'+id+'"'));
   assert.ok(body.includes('data-manual-ad-ready="true"'));
   const csp=r.headers.get('Content-Security-Policy'),nonce=csp.match(/'nonce-([^']+)'/)[1];
   assert.ok(csp.includes("'strict-dynamic'"));assert.ok(body.includes('nonce="'+nonce+'" src="/catalog-ads.js"'));
   assert.ok(!body.includes('http-equiv="Content-Security-Policy"'));
   assert.ok(!body.includes('content="no-referrer"'));
   assert.equal(r.headers.get('Cache-Control'),'private, no-store');
   const another=await worker.fetch(new Request(publicOrigin+path),env);
   assert.notEqual(another.headers.get('Content-Security-Policy'),csp);
 }
});
test('fail closed on every missing flag and alternate origin or page',async()=>{
 for(const value of [undefined,'false','True']){
   for(const flag of ['COREFETCH_ADMIN_ISOLATED','COREFETCH_ADMIN_ORIGIN','COREFETCH_WEB_ADS_ENABLED','COREFETCH_ADS_CONSENT_READY']){
     const r=await worker.fetch(new Request(publicOrigin+'/'),{...env,[flag]:value});
     assert.doesNotMatch(await r.text(),/data-manual-ad-ready|catalog-ads\.js/);
   }
 }
 for(const address of [adminOrigin+'/',adminOrigin+'/details',publicOrigin+'/about.html']) {
   const r=await worker.fetch(new Request(address),env);
   assert.doesNotMatch(await r.text(),/data-manual-ad-ready|catalog-ads\.js/);
 }
 const privacy=await worker.fetch(new Request(publicOrigin+'/privacy'),env);
 assert.match(await privacy.text(),/may show manually placed Google AdSense/);
 const dormant=await worker.fetch(new Request(publicOrigin+'/privacy'),{...env,COREFETCH_ADS_CONSENT_READY:'false'});
 assert.match(await dormant.text(),/does not serve ads/);
});
