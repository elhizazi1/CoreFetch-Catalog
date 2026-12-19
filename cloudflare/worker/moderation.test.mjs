import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {rolesFor,setManager,readManagers,runModeration,makeModerationApi} from './corefetch-moderation.mjs';
import {handlePublicReviews,buildAdminSnapshot} from './corefetch-reviews.mjs';
const repo='https://api.github.com/repos/elhizazi1/CoreFetch-Reviews';
const now=Date.now();
const review={id:52,issue_url:repo+'/issues/7',body:'Do not render <script> as markup',created_at:'2026-12-06T10:00:00Z',user:{login:'ordinary'}};
const adminEntry={comment:review,appTitle:'RawanIDE'};
function stubDb(){
  const db=new DatabaseSync(':memory:');
  db.exec(readFileSync(new URL('./moderation.sql',import.meta.url),'utf8')+
    'CREATE TABLE public_review_snapshot(id INTEGER PRIMARY KEY,updated_at INTEGER,payload TEXT);');
  db.prepare('INSERT INTO public_review_snapshot VALUES(1,?,?)').run(now,JSON.stringify({'me.elhizazi.rawanide':[review]}));
  db.prepare('INSERT INTO admin_review_snapshot VALUES(1,?,?)').run(now,JSON.stringify([adminEntry]));
  return {db,prepare(q){
    let params=[];
    const st=db.prepare(q);
    return {bind(...v){params=v;return this;},async first(){return st.get(...params);},async all(){return {results:st.all(...params)};},
      async run(){st.run(...params);}};
  },async batch(statements){
    db.exec('BEGIN');
    try{for(const st of statements)await st.run();db.exec('COMMIT');}
    catch(e){db.exec('ROLLBACK');throw e;}
  }};
}
function setup(){
  const ADS_DB=stubDb(), calls=[];
  const env={ADS_DB,ADMIN_GITHUB_ID:'1',COREFETCH_MODERATION_ENABLED:'true',COREFETCH_REVIEW_WRITE_TOKEN:'github_pat_callback_fixture'};
  const auth='gho_moderator_fixture_valid';
  const firebase=async()=>({headers:{Authorization:'Bearer test'},collection:'https://firestore.googleapis.com/v1/projects/test/databases/(default)/documents/banned_apps'});
  const fetcher=async(url,init={})=>{
    const u=new URL(url);calls.push([u.href,init.method||'GET',init.body]);
    if(u.href==='https://api.github.com/user')return init.headers.Authorization==='Bearer '+auth?Response.json({id:2,type:'User',login:'moderator'}):new Response(null,{status:401});
    if(u.href==='https://api.github.com/users/ordinary')return Response.json({id:3,type:'User',login:'ordinary'});
    if(u.href===repo+'/issues/comments/52'&&init.method==='DELETE')return new Response(null,{status:204});
    if(u.hostname==='firestore.googleapis.com')return Response.json({documents:[]});
    throw new Error('Unexpected mock request: '+u);
  };
  return {env,calls,firebase,fetcher,api:makeModerationApi(firebase,fetcher),auth};
}
const origin='https://corefetch.siwane.workers.dev';
const get=(path,headers={})=>new Request(origin+path,{headers});
const post=(auth,body)=>new Request(origin+'/api/moderation/action',{method:'POST',headers:{Authorization:'Bearer '+auth,'Content-Type':'application/json'},body:JSON.stringify(body)});
test('roles use immutable IDs; delegates cannot grant roles or inherit ungranted powers; revocation is immediate',async()=>{
  const {env,api,auth,calls}=setup(), owner=await rolesFor(env,'1');
  assert.equal((await api(post(auth,{action:'hide',commentId:52}),env)).status,403);
  await setManager(env,owner,{githubId:'2',login:'moderator'},['comments.hide']);
  const after=await rolesFor(env,'2');
  assert.deepEqual(after.permissions,['comments.hide']);
  await assert.rejects(setManager(env,after,{githubId:'3',login:'ordinary'},['users.ban']),{status:403});
  assert.equal((await api(post(auth,{action:'delete',commentId:52}),env)).status,403);
  assert.ok(!calls.some(x=>x[1]==='DELETE'));
  assert.equal((await api(post(auth,{action:'hide',commentId:52}),env)).status,200);
  const stored=await readManagers(env,owner);
  assert.deepEqual(stored,[{githubId:'2',login:'moderator',permissions:['comments.hide']}]);
  await setManager(env,owner,{githubId:'2'},[]);
  assert.equal((await api(post(auth,{action:'restore',commentId:52}),env)).status,403);
});
test('hide and restore are reflected for guests immediately, and deletion leaves a tombstone',async()=>{
  const {env,firebase,fetcher,api}=setup(), owner=await rolesFor(env,'1');
  const req=get('/api/reviews?package=me.elhizazi.rawanide');
  assert.equal((await (await handlePublicReviews(req,env)).json()).comments.length,1);
  await runModeration(env,owner,{action:'hide',commentId:52},fetcher,firebase);
  assert.deepEqual((await (await api(get('/api/moderation/hidden'),env)).json()).ids,[52]);
  const hidden=await handlePublicReviews(req,env);
  assert.equal(hidden.headers.get('Cache-Control'),'no-store');
  assert.deepEqual((await hidden.json()).comments,[]);
  await runModeration(env,owner,{action:'restore',commentId:52},fetcher,firebase);
  assert.equal((await (await handlePublicReviews(req,env)).json()).comments.length,1);
  await runModeration(env,owner,{action:'delete',commentId:52},fetcher,firebase);
  await assert.rejects(runModeration(env,owner,{action:'restore',commentId:52},fetcher,firebase),{status:409});
  assert.deepEqual((await (await handlePublicReviews(req,env)).json()).comments,[]);
});
test('write token is opt-in, ban permissions independent, and owner is protected from a delegated ban',async()=>{
  const {env,api,auth,calls}=setup(); delete env.COREFETCH_REVIEW_WRITE_TOKEN;
  const owner=await rolesFor(env,'1');
  assert.ok(!owner.permissions.includes('comments.delete'));
  await setManager(env,owner,{githubId:'2',login:'moderator'},['users.ban']);
  assert.equal((await api(post(auth,{action:'ban',login:'elhizazi1'}),env)).status,400);
  assert.equal((await api(post(auth,{action:'unban',login:'ordinary'}),env)).status,403);
  assert.equal((await api(post(auth,{action:'ban',login:'ordinary',reason:'test',durationDays:1}),env)).status,200);
  assert.ok(calls.some(([path,method,body])=>path.endsWith('/banned_users/ordinary')&&method==='PATCH'&&JSON.parse(body).fields.expiresAt.timestampValue));
});
test('the admin queue keeps GitHub issues without a package tag, and excludes pull requests',()=>{
  const entries=buildAdminSnapshot([{number:7,title:'RawanIDE []'},{number:8,title:'PR',pull_request:{}}],[review,{...review,id:53,issue_url:repo+'/issues/8'}]);
  assert.equal(entries.length,1);assert.equal(entries[0].appTitle,'RawanIDE []');
});
