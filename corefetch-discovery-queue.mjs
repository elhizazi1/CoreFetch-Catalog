const REPO=/^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9_.-]{1,100}$/;
const valid=s=>typeof s==='string'&&REPO.test(s)&&! /\/\.{1,2}$/.test(s);
const active=s=>s!=='completed';
const hour=3600e3, day=24*hour;
const TOPICS=['shizuku','shizucorefetch','corefetch'];
const TOPIC_REQUEST_BUDGET=6, PAGE_SIZE=50, GITHUB_CAP=1000, second=1000;
const isoSecond=ms=>new Date(ms).toISOString().replace('.000Z','Z');
const slots=new Intl.DateTimeFormat('en-CA',{timeZone:'Africa/Casablanca',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
export const COMMUNITY='elhizazi1/CoreFetch-Community';

export function localSlot(epoch){
  if(!Number.isFinite(epoch))return null;
  const p=Object.fromEntries(slots.formatToParts(new Date(epoch)).map(({type,value})=>[type,value]));
  return (p.hour==='10'||p.hour==='18')&&Number(p.minute)<15 ? p.year+'-'+p.month+'-'+p.day+'T'+p.hour : null;
}
export function approvedSlug(comment,owner){
  if(!Number.isSafeInteger(owner)||owner<=0||comment?.user?.id!==owner)return null;
  const m=/^\/approve[ \t]+https:\/\/github\.com\/([^/\s]+\/[^/\s]+?)\/?(?:[ \t]+(?:\/?role[ \t]+)?(?:mandatory|required|optional|secondary))?$/i.exec(String(comment.body||'').trim());
  return m&&valid(m[1])?m[1]:null;
}
const log=(status,fields={})=>{console.info('CoreFetch discovery',status,JSON.stringify(fields));return {status,...fields};};
async function setup(db){
  await db.batch([
    db.prepare('CREATE TABLE IF NOT EXISTS cf_discovery_queue_v1 (slug TEXT PRIMARY KEY, display TEXT NOT NULL, revision INTEGER NOT NULL, attempted_revision INTEGER, attempted_at INTEGER NOT NULL DEFAULT 0, priority INTEGER NOT NULL DEFAULT 0)'),
    db.prepare('CREATE TABLE IF NOT EXISTS cf_discovery_slots_v1 (slot TEXT PRIMARY KEY, claimed_at INTEGER NOT NULL)'),
    db.prepare('CREATE TABLE IF NOT EXISTS cf_discovery_topic_cursor_v1 (id INTEGER PRIMARY KEY CHECK (id=1), last_tick INTEGER NOT NULL, target INTEGER NOT NULL, work TEXT NOT NULL)')
  ]);
}
async function published(env){
  const res=await env.ASSETS.fetch(new Request('https://corefetch.siwane.xyz/catalog.json'));
  if(!res.ok)throw Error('catalog_unavailable');
  const bytes=await res.arrayBuffer();
  if(bytes.byteLength>20*1024*1024)throw Error('catalog_out_of_bounds');
  const data=JSON.parse(new TextDecoder().decode(bytes));
  if(!Array.isArray(data.apps)||!data.apps.length)throw Error('catalog_invalid');
  return new Set(data.apps.map(x=>x.repository).filter(valid).map(x=>x.toLowerCase()));
}
async function githubSources(call, known, jobs){
  const candidates=new Map();
  function add(slug,revision,priority){
    if(!valid(slug)||!Number.isSafeInteger(revision)||revision<=0||known.has(slug.toLowerCase()))return;
    const key=slug.toLowerCase(),old=candidates.get(key);
    candidates.set(key,[slug,Math.max(revision,old?.[1]||0),Math.max(priority,old?.[2]||0)]);
  }
  // Keep the original per-hour search request budget. Prioritize unfinished
  // pages/ranges while giving each topic a turn before spending spare requests.
  const topicFailures=new Set(), cappedTopics=new Set();
  for(let request=0,index=0;request<TOPIC_REQUEST_BUDGET;request++){
    let topic=null;
    for(let k=0;k<TOPICS.length;k++){
      const next=TOPICS[index++%TOPICS.length];
      if(jobs[next]?.length&&!topicFailures.has(next)){topic=next;break;}
    }
    if(!topic)break;
    const list=jobs[topic], {start,end,page}=list[0];
    const q=new URLSearchParams({q:'topic:'+topic+' is:public archived:false pushed:'+isoSecond(start)+'..'+isoSecond(end),
      sort:'updated',order:'desc',per_page:String(PAGE_SIZE),page:String(page)});
    let data;
    try{
      const res=await call('/search/repositories?'+q);
      if(res.ok)data=await res.json();
    }catch{ /* Retain this exact range/page for the next tick. */ }
    if(!Array.isArray(data?.items)||data.incomplete_results||!Number.isSafeInteger(data.total_count)||data.total_count<0){
      topicFailures.add(topic);continue;
    }
    for(const r of data.items)if(r?.private===false&&!r.archived)add(r.full_name,Date.parse(r.pushed_at),0);
    // Avoid deep unstable pagination. Split at whole seconds with no overlap
    // or gap; a one-second slice can still use GitHub's native pagination cap.
    if(page===1&&data.total_count>2*PAGE_SIZE&&start<end){
      const midpoint=start+Math.floor((end-start)/(2*second))*second;
      list.splice(0,1,{start:midpoint+second,end,page:1},{start,end:midpoint,page:1});
    }else{
      if(data.total_count>GITHUB_CAP)cappedTopics.add(topic);
      if(data.items.length<PAGE_SIZE||page*PAGE_SIZE>=Math.min(data.total_count,GITHUB_CAP))list.shift();
      else list[0].page=page+1;
    }
  }
  let community='ok';
  try{
    const repo=await call('/repos/'+COMMUNITY).then(x=>x.ok?x.json():null);
    if(!repo||repo.private||repo.full_name?.toLowerCase()!==COMMUNITY.toLowerCase()||!Number.isSafeInteger(repo.owner?.id))throw Error('community_not_ready');
    const q=new URLSearchParams({state:'open',labels:'catalog-approved',sort:'updated',direction:'desc',per_page:'12'});
    const issues=await call('/repos/'+COMMUNITY+'/issues?'+q).then(x=>x.ok?x.json():null);
    if(!Array.isArray(issues))throw Error('community_issues_unavailable');
    for(const issue of issues){
      if(issue.pull_request||!Number.isSafeInteger(issue.number)||!issue.labels?.some(l=>l.name==='catalog-approved')||!issue.comments)continue;
      const pages=Math.min(1,Math.ceil(issue.comments/50));
      for(let page=pages;page>=1;page--){
        const comments=await call('/repos/'+COMMUNITY+'/issues/'+issue.number+'/comments?per_page=50&page='+page).then(x=>x.ok?x.json():null);
        if(!Array.isArray(comments)){community='partial';break;}
        const approved=[...comments].reverse().find(c=>approvedSlug(c,repo.owner.id));
        if(approved){add(approvedSlug(approved,repo.owner.id),Date.parse(approved.updated_at||approved.created_at),1);break;}
      }
      if(issue.comments>50)community='partial';
    }
    if(issues.length===12)community='partial';
  }catch{community='unavailable';}
  return {candidates:[...candidates.values()],topicFailures:[...topicFailures],cappedTopics:[...cappedTopics],community};
}
export {githubSources};

export async function discoveryTick(event,env,request=fetch){
  const mode=env.COREFETCH_DISCOVERY_MODE;
  const epoch=event.scheduledTime;
  if(!['observe','live'].includes(mode)||!Number.isFinite(epoch))return {status:'off'};
  const hourly=new Date(epoch).getUTCMinutes()===0;
  const slot=localSlot(epoch);
  if(!hourly&&!slot)return {status:'not_due'};
  const token=env.COREFETCH_GITHUB_TOKEN?.trim(), repo=env.GITHUB_REPOSITORY, ref=env.GITHUB_REF;
  const db=env.CATALOG_DB??env.ADS_DB;
  if(!db||!token||!valid(repo)||ref!=='main'||env.GITHUB_WORKFLOW!=='shizuku-catalog.yml')return log('configuration_missing');
  const api='/repos/'+repo+'/actions/workflows/';
  const headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','Content-Type':'application/json','User-Agent':'CoreFetch-Discovery'};
  const call=(path,body)=>request('https://api.github.com'+path,{redirect:'manual',headers,...(body?{method:'POST',body:JSON.stringify(body)}:{})});
  await setup(db);
  // Check an existing reservation before loading the catalog or inspecting workflow runs again.
  if(!hourly&&slot&&await db.prepare('SELECT slot FROM cf_discovery_slots_v1 WHERE slot = ?').bind(slot).first())return {status:'already_dispatched'};
  const known=await published(env);
  let evidence={};
  if(hourly){
    const cursor=await db.prepare('SELECT last_tick,target,work FROM cf_discovery_topic_cursor_v1 WHERE id=1').first();
    if(!cursor||cursor.last_tick<epoch){
      const prior=cursor?JSON.parse(cursor.work):{};
      const resuming=TOPICS.some(topic=>prior[topic]?.length);
      const watermark=await db.prepare("SELECT claimed_at FROM cf_discovery_slots_v1 WHERE slot = 'source-watermark'").first();
      // Catch up an old watermark by walking consecutive capped windows instead
      // of dropping the gap. Entries older than queue retention remain out of scope.
      const since=Math.floor(Math.max(epoch-14*day,Math.min(epoch-3*hour,(watermark?.claimed_at||epoch)-2*hour))/second)*second;
      const target=resuming?cursor.target:Math.floor(Math.min(epoch,since+2*day)/second)*second;
      const jobs=resuming?prior:Object.fromEntries(TOPICS.map(topic=>[topic,[{start:since,end:target,page:1}]]));
      const found=await githubSources(call,known,jobs);
      for(let off=0;off<found.candidates.length;off+=40){
        await db.batch(found.candidates.slice(off,off+40).map(([slug,revision,priority])=>db.prepare(
          'INSERT INTO cf_discovery_queue_v1 (slug,display,revision,priority) VALUES (?,?,?,?) ON CONFLICT(slug) DO UPDATE SET display=excluded.display, revision=MAX(revision,excluded.revision), priority=MAX(priority,excluded.priority)')
          .bind(slug.toLowerCase(),slug,revision,priority)));
      }
      const remaining=TOPICS.reduce((n,topic)=>n+(jobs[topic]?.length||0),0);
      const write=db.prepare('INSERT INTO cf_discovery_topic_cursor_v1 (id,last_tick,target,work) VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET last_tick=excluded.last_tick,target=excluded.target,work=excluded.work WHERE last_tick=?')
        .bind(epoch,target,JSON.stringify(jobs),cursor?.last_tick??-1);
      const effects=[write];
      if(!remaining)effects.push(db.prepare("INSERT INTO cf_discovery_slots_v1 (slot,claimed_at) SELECT 'source-watermark',? WHERE (SELECT last_tick FROM cf_discovery_topic_cursor_v1 WHERE id=1 AND target=?)=? AND (SELECT work FROM cf_discovery_topic_cursor_v1 WHERE id=1)=? ON CONFLICT(slot) DO UPDATE SET claimed_at=MAX(claimed_at,excluded.claimed_at)")
        .bind(target,target,epoch,JSON.stringify(jobs)));
      await db.batch(effects);
      await db.batch([
        db.prepare("DELETE FROM cf_discovery_slots_v1 WHERE slot <> 'source-watermark' AND claimed_at < ?").bind(epoch-7*day),
        db.prepare('DELETE FROM cf_discovery_queue_v1 WHERE priority=0 AND revision < ?').bind(epoch-14*day)
      ]);
      evidence={candidates:found.candidates.length,partialTopics:found.topicFailures,cappedTopics:found.cappedTopics,resuming,remaining,community:found.community};
      log('observed',evidence);
    }
  }
  if(!slot||mode!=='live')return {status:'observed',...evidence};
  const stale=()=>typeof event.cron==='string'&&localSlot(Date.now())!==slot;
  if(stale())return {status:'late_dispatch_deferred'};
  const pending=(await db.prepare('SELECT slug,display,revision FROM cf_discovery_queue_v1 WHERE revision > COALESCE(attempted_revision,0) OR (attempted_at > 0 AND attempted_at < ? AND revision > ?) ORDER BY priority DESC, attempted_at ASC, revision DESC LIMIT 100')
    .bind(epoch-2*day,epoch-14*day).all()).results??[];
  const selected=pending.filter(r=>valid(r.display)&&!known.has(r.slug)).slice(0,12);
  if(!selected.length)return {status:'no_candidates'};
  const onPublic=env.COREFETCH_PUBLIC_RUNNERS==='true';
  const publicToken=env.COREFETCH_PUBLIC_ACTIONS_TOKEN?.trim();
  const runnerRepo=env.COREFETCH_PUBLIC_RUNNER_REPOSITORY?.trim();
  if(onPublic&&(!publicToken||!valid(runnerRepo)))return log('public_dispatch_not_configured');
  const writerApi=onPublic?'/repos/'+runnerRepo+'/actions/workflows/':api;
  const writer=onPublic?(path,body)=>request('https://api.github.com'+path,{redirect:'manual',
    headers:{...headers,Authorization:'Bearer '+publicToken},...(body?{method:'POST',body:JSON.stringify(body)}:{})}):call;
  const checks=[[call,api,'shizuku-catalog.yml'],[call,api,'corefetch-storefront.yml']];
  if(onPublic)checks.unshift([writer,writerApi,'shizuku-catalog.yml']);
  for(const [requestRuns,base,workflow] of checks){
    const r=await requestRuns(base+workflow+'/runs?per_page=20');
    if(!r.ok||Number(r.headers.get('x-ratelimit-remaining'))<850)return log('writer_status_unavailable',{code:r.status});
    const runs=(await r.json()).workflow_runs;
    if(!Array.isArray(runs)||runs.some(x=>active(x.status)))return log('writer_busy');
  }
  if(stale())return {status:'late_dispatch_deferred'};
  const claim=await db.prepare('INSERT OR IGNORE INTO cf_discovery_slots_v1 (slot,claimed_at) VALUES (?,?)').bind(slot,epoch).run();
  if(claim.meta?.changes!==1)return {status:'already_dispatched'};
  // Keep the reservation on an uncertain response. Candidates themselves remain queued.
  const r=await writer(writerApi+'shizuku-catalog.yml/dispatches',{ref,inputs:{trigger_source:'cloudflare-discovery',discovery_repo:selected.map(x=>x.display).join(',')}});
  if(![200,204].includes(r.status))return log('dispatch_refused',{code:r.status});
  await db.batch(selected.map(row=>db.prepare('UPDATE cf_discovery_queue_v1 SET attempted_revision=?,attempted_at=? WHERE slug=?')
    .bind(row.revision,epoch,row.slug)));
  return log('dispatched',{selected:selected.length,slot});
}
