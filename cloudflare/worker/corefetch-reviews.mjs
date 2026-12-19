import {commentStates} from './corefetch-moderation.mjs';

const repo='https://api.github.com/repos/elhizazi1/CoreFetch-Reviews';
const pkgPattern=/^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$/;
const packageKey=value=>typeof value==='string'&&value.length<=200&&pkgPattern.test(value)?value.toLowerCase():null;
const reactionKeys=['+1','-1','laugh','hooray','confused','heart','rocket','eyes'];
const maxPayload=750000;
const maxPerApp=50;
const schema=`CREATE TABLE IF NOT EXISTS public_review_snapshot(
  id INTEGER PRIMARY KEY CHECK(id = 1), updated_at INTEGER NOT NULL, payload TEXT NOT NULL
)`;
const text=(value,limit)=>typeof value==='string'?value.slice(0,limit):null;
function publicHttps(value,host) {
  try {const u=new URL(value);return u.origin==='https://'+host&&!u.username&&!u.password?u.href:null;}
  catch {return null;}
}
function cleanComment(c){
    const user=c.user?.login&&typeof c.user.login==='string'?{
      login:c.user.login.slice(0,100),
      avatar_url:publicHttps(c.user.avatar_url,'avatars.githubusercontent.com'),
      html_url:publicHttps(c.user.html_url,'github.com')
    }:null;
    const reactions=Object.fromEntries(reactionKeys.filter(k=>Number.isSafeInteger(c.reactions?.[k])&&c.reactions[k]>0).map(k=>[k,c.reactions[k]]));
    return {id:c.id,body:c.body.slice(0,1200),created_at:text(c.created_at,40),updated_at:text(c.updated_at,40),
      html_url:publicHttps(c.html_url,'github.com'),issue_url:c.issue_url,user,corefetch_reactions:reactions};
}
export function buildAdminSnapshot(issues,comments) {
  const titles=new Map(issues.filter(v=>safeIssue(v)).map(v=>[v.number,text(v.title,160)||'']));
  const seen=new Set(), entries=[];
  for(const c of comments) {
    if(!Number.isSafeInteger(c?.id)||c.id<=0||seen.has(c.id)||typeof c.body!=='string'||typeof c.created_at!=='string'
       ||typeof c.issue_url!=='string'||!c.issue_url.startsWith(repo+'/issues/'))continue;
    const suffix=c.issue_url.slice((repo+'/issues/').length);
    if(!/^\d+$/.test(suffix)||!titles.has(Number(suffix)))continue;
    seen.add(c.id); entries.push({comment:cleanComment(c),appTitle:titles.get(Number(suffix))});
  }
  return entries.sort((a,b)=>b.comment.id-a.comment.id);
}
const safeIssue=v=>Number.isSafeInteger(v?.number)&&v.number>0&&!v.pull_request;
export function buildSnapshot(issues,comments) {
  const mapping=new Map();
  for (const issue of issues) {
    if (!Number.isSafeInteger(issue?.number)||issue.number<=0||issue.pull_request) continue;
    const pkg=packageKey(typeof issue.title==='string'?issue.title.trim().match(/ \[([^\[\]]+)\]$/)?.[1]:null);
    if (pkg) mapping.set(issue.number,pkg);
  }
  const result=Object.create(null);
  const seen=new Set();
  // GitHub pages can overlap if reviews are edited while the scan is running.
  for (const c of [...comments].sort((a,b)=>(b?.id??0)-(a?.id??0))) {
    if (!Number.isSafeInteger(c?.id)||c.id<=0||seen.has(c.id)||typeof c.issue_url!=='string'||!c.issue_url.startsWith(repo+'/issues/')) continue;
    const issue=c.issue_url.slice((repo+'/issues/').length);
    if (!/^\d+$/.test(issue)) continue;
    const pkg=mapping.get(Number(issue));
    if (!pkg||typeof c.body!=='string'||typeof c.created_at!=='string') continue;
    const list=result[pkg]??(result[pkg]=[]);
    if (list.length>=maxPerApp) continue;
    seen.add(c.id);
    list.push(cleanComment(c));
  }
  for(const list of Object.values(result))list.reverse();
  return result;
}
async function github(fetcher,path) {
  const res=await fetcher(repo+path,{redirect:'manual',signal:AbortSignal.timeout(8000),
    headers:{Accept:'application/vnd.github+json','User-Agent':'CoreFetch-Public-Reviews'}});
  if(path===''&&(res.status===404||res.status===410))return null;
  if(!res.ok)throw new Error('GitHub HTTP '+res.status);
  return res.json();
}
async function pages(fetcher,path) {
  const out=[];
  for(let p=1;p<=8;p++){
    const data=await github(fetcher,path+(path.includes('?')?'&':'?')+'per_page=100&page='+p);
    if(!Array.isArray(data)||data.length>100)throw new Error('Invalid GitHub page');
    out.push(...data);
    if(data.length<100)return out;
  }
  throw new Error('Review page cap reached');
}
export async function syncPublicReviews(env,fetcher=fetch,now=Date.now()) {
  const db=env.ADS_DB;
  if(!db)return;
  await db.prepare(schema).run();
  const moderation=env.COREFETCH_MODERATION_ENABLED==='true';
  const metadata=await github(fetcher,'');
  if(metadata?.private!==false||metadata.visibility!=='public') {
    const clear=db.prepare('DELETE FROM public_review_snapshot WHERE id=1');
    if(moderation)await db.batch([clear,db.prepare('DELETE FROM admin_review_snapshot WHERE id=1')]);else await clear.run();
    return;
  }
  const issues=await pages(fetcher,'/issues?state=all&sort=created&direction=desc');
  const comments=await pages(fetcher,'/issues/comments?sort=created&direction=desc');
  const payload=JSON.stringify(buildSnapshot(issues,comments));
  if(new TextEncoder().encode(payload).length>maxPayload)throw new Error('Review snapshot cap reached');
  const publicWrite=db.prepare('INSERT INTO public_review_snapshot(id,updated_at,payload) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at,payload=excluded.payload WHERE excluded.updated_at>=public_review_snapshot.updated_at')
    .bind(now,payload);
  if(!moderation){await publicWrite.run();return;}
  const admin=JSON.stringify(buildAdminSnapshot(issues,comments));
  if(new TextEncoder().encode(admin).length>1_650_000)throw new Error('Admin review snapshot cap reached');
  const adminWrite=db.prepare('INSERT INTO admin_review_snapshot(id,updated_at,payload) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at,payload=excluded.payload WHERE excluded.updated_at>=admin_review_snapshot.updated_at').bind(now,admin);
  await db.batch([publicWrite,adminWrite]);
}
const respond=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':status===200?'public, max-age=60':'no-store','X-Content-Type-Options':'nosniff'}});
export async function handlePublicReviews(req,env) {
  if(req.method!=='GET')return new Response(null,{status:405,headers:{Allow:'GET','Cache-Control':'no-store'}});
  const values=new URL(req.url).searchParams.getAll('package');
  const pkg=values.length===1?packageKey(values[0]):null;
  if(!pkg)return respond({error:'invalid_package'},400);
  try {
    const row=await env.ADS_DB.prepare("SELECT updated_at,json_extract(payload,?) AS comments FROM public_review_snapshot WHERE id=1")
      .bind('$."'+pkg+'"').first();
    if(!row||Date.now()-row.updated_at>24*60*60*1000)return respond({error:'reviews_unavailable'},503);
    const comments=row.comments==null?[]:JSON.parse(row.comments);
    const states=await commentStates(env,comments.map(c=>c.id));
    const visible={package:pkg,updated_at:row.updated_at,comments:comments.filter(c=>!states.has(c.id))};
    return env.COREFETCH_MODERATION_ENABLED==='true'?Response.json(visible,{headers:{'Cache-Control':'no-store'}}):respond(visible);
  } catch {
    return respond({error:'reviews_unavailable'},503);
  }
}
