import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {handlePublicReviews,syncPublicReviews,buildSnapshot} from './corefetch-reviews.mjs';

const base='https://api.github.com/repos/elhizazi1/CoreFetch-Reviews';
const issue={number:4,title:'Sample [org.example.App]'};
const comment={id:1,body:'Public review',created_at:'2026-12-06T00:00:00Z',
 issue_url:base+'/issues/4',user:{login:'guest-fixture',email:'private@example.org'},
 reactions:{'+1':2,url:base},author_association:'NONE'};
const db=()=>{
 const sqlite=new DatabaseSync(':memory:');
 return {prepare(sql){const req=sqlite.prepare(sql);return {
  bind(...args){return {async first(){return req.get(...args);},async run(){return req.run(...args);}};},
  async run(){return req.run();}
 };}};
};
const request=(pkg='org.example.App',method='GET')=>new Request('https://corefetch.example/api/reviews?package='+encodeURIComponent(pkg),{method});
test('guest reads public snapshot without GitHub and reads last good snapshot after GitHub is rate limited',async()=>{
 const env={ADS_DB:db()};
 assert.equal((await handlePublicReviews(request(),env)).status,503);
 let calls=0;
 await syncPublicReviews(env,async(input,init)=>{
  calls++;
  assert.equal(init.headers.Authorization,undefined);
  assert.ok(input.startsWith(base));
  if(input===base)return Response.json({private:false,visibility:'public'});
  if(input.includes('/issues/comments?'))return Response.json([comment,{...comment,id:2,issue_url:base+'/issues/5'}]);
  return Response.json([issue,{...issue,number:5,pull_request:{}}]);
 });
 assert.equal(calls,3);
 await assert.rejects(syncPublicReviews(env,async()=>new Response(null,{status:429})),/429/);
 const response=await handlePublicReviews(request(),env), data=await response.json();
 assert.equal(response.status,200);
 assert.equal(data.package,'org.example.app');
 assert.equal(data.comments.length,1);
 assert.equal(data.comments[0].body,comment.body);
 assert.deepEqual(data.comments[0].corefetch_reactions,{'+1':2});
 assert.equal(data.comments[0].user.email,undefined);
 assert.deepEqual((await (await handlePublicReviews(request('org.example.none'),env)).json()).comments,[]);
 assert.equal((await handlePublicReviews(request('a."e'),env)).status,400);
 assert.equal((await handlePublicReviews(request('org.example.app','POST'),env)).status,405);
});

test('no snapshot is served for a missing source repository',async()=>{
 const env={ADS_DB:db()};
 await syncPublicReviews(env,async url=>Response.json(url===base?{private:false,visibility:'public'}:[]));
 assert.equal((await handlePublicReviews(request(),env)).status,200);
 await syncPublicReviews(env,async()=>new Response(null,{status:404}));
 assert.equal((await handlePublicReviews(request(),env)).status,503);
});
test('snapshot expires on a prolonged upstream failure and comment ids are isolated',async()=>{
 const env={ADS_DB:db()};
 await syncPublicReviews(env,async url=>Response.json(url===base?{private:false,visibility:'public'}:[]),Date.now()-25*60*60*1000);
 assert.equal((await handlePublicReviews(request(),env)).status,503);
 const data=buildSnapshot([issue], [comment,{...comment,body:'Duplicate'},{...comment,id:2,issue_url:'https://elsewhere.example/issues/4'}]);
 assert.equal(data['org.example.app'].length,1);
 assert.equal(data['org.example.app'][0].body,comment.body);
});
