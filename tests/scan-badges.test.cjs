const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync(new URL('../site/store.js','file://'+__filename),'utf8');
const scanner=source.slice(source.indexOf("const SCAN_URL="),source.indexOf("function vtShield("));
function setup(){
  const ctx=vm.createContext({URL});
  vm.runInContext(`const rec=x=>x&&typeof x==='object'&&!Array.isArray(x)?x:{};const str=x=>typeof x==='string'?x.trim():'';const bytes=x=>Number.isFinite(x)&&x>0?x:0;const https=x=>{try{let u=new URL(str(x));return u.protocol==='https:'&&!u.username&&!u.password?u.href:''}catch{return ''}};const t=x=>x;`+scanner+`
  globalThis.api={
    load(data){const p=parseScan(data);scanResults=p.records;scanPackages=p.packages;scanFeedState='ready'},
    check(a){return vtState(a)?.kind},
    result(a){return vtOf(a)},
    fail(){scanFeedState='unavailable'}
  }`,ctx);
  return ctx.api;
}
const url='https://github.com/example/test/releases/download/v1/test.apk';
const sha='a'.repeat(64),report='https://www.virustotal.com/gui/file/'+sha;
const app={pk:'org.example.test',apk:url,tag:'v1',size:1024};
const clean={package:app.pk,apkUrl:url,releaseTag:app.tag,apkSize:app.size,status:'scanned',level:'clean',sha256:sha,vtUrl:report,engines:{malicious:0,suspicious:0,total:66},scannedAt:'2026-12-31T00:00:00Z'};
const data=(...apps)=>({schemaVersion:1,apps});
test('show only exact APK identity and never reuse a scan for a changed artifact',()=>{
  const a=setup();a.load(data(clean));
  assert.equal(a.check(app),'scanned');assert.equal(a.result(app).flagged,0);assert.equal(a.result(app).total,66);
  for(const changed of [{...app,tag:'v2'},{...app,size:2048},{...app,apk:url+'-new'}]){
    assert.equal(a.check(changed),'updated');assert.equal(a.result(changed),null);
  }
  assert.equal(a.check({...app,pk:'org.example.other'}),'unscanned');
});
test('explicit states are neutral and cannot carry an affirmative scan result',()=>{
  const a=setup();assert.equal(a.check(app),'loading');a.fail();assert.equal(a.check(app),'unavailable');
  for(const status of ['too_large','pending','error','not_found']){
    a.load(data({...clean,status}));assert.equal(a.check(app),status);assert.equal(a.result(app),null);
  }
  a.load(data());assert.equal(a.check(app),'unscanned');
  for(const flag of ['fd','iz','playOnly'])assert.equal(a.check({...app,[flag]:true}),'excluded');
  assert.equal(a.check({...app,statusOnly:true}),undefined);
});
test('malformed or ambiguous records never produce positive safety claims',()=>{
  const a=setup();
  for(const record of [{...clean,vtUrl:report+'/invalid'}, {...clean,sha256:'b'.repeat(64)}, {...clean,engines:{malicious:1,total:66}}, {...clean,engines:{malicious:0,total:0}}]){
    a.load(data(record));assert.equal(a.check(app),'unavailable');assert.equal(a.result(app),null);
  }
  a.load(data(clean,clean));assert.equal(a.check(app),'unavailable');
  assert.throws(()=>a.load({schemaVersion:0,apps:[]}));
});
test('all locale files include explicit badge and state copy and detailed counts',()=>{
  for(const lang of ['ar','en','zh']){
    const m=JSON.parse(fs.readFileSync(new URL('../site/'+lang+'.json','file://'+__filename),'utf8'));
    for(const suffix of ['Pending','TooLarge','Error','NotFound','Updated','Unscanned','Excluded','Unavailable','Loading'])
      for(const prefix of ['vtBadge','vtState'])assert.ok(m[prefix+suffix],lang+' '+prefix+suffix);
    for(const key of ['vtFlaggedEngines','vtTotalEngines','vtDisclaimer'])assert.ok(m[key]);
  }
});
