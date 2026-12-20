const central='https://api.github.com/repos/elhizazi1/CoreFetch-Reviews';
const prefix='/api/moderation/';
export const availablePermissions=Object.freeze(['comments.hide','comments.delete','users.ban','users.unban']);
const actions={hide:'comments.hide',restore:'comments.hide',delete:'comments.delete',ban:'users.ban',unban:'users.unban'};
const idOk=value=>typeof value==='string'&&/^[1-9]\d{0,18}$/.test(value);
const safeNumber=value=>Number.isSafeInteger(value)&&value>0;
const loginOk=value=>typeof value==='string'&&/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$/.test(value);
const enabled=env=>env.COREFETCH_MODERATION_ENABLED==='true'&&!!env.ADS_DB&&idOk(env.ADMIN_GITHUB_ID);
const validToken=value=>typeof value==='string'&&/^[A-Za-z0-9_]{20,4096}$/.test(value);
const assert=(ok,status,code)=>{if(!ok)throw Object.assign(new Error(code),{status,code});};
const epoch=()=>Date.now();
const response=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
const ghHeaders=(token)=>({Accept:'application/vnd.github+json','User-Agent':'CoreFetch-Moderation','X-GitHub-Api-Version':'2022-11-28',...(token?{Authorization:'Bearer '+token}:{})});
// 'manual' works on every Workers compatibility date ('error' needs the fetch_redirect_error flag); redirects are still refused.
const call=async(fetcher,url,init={})=>{
  const res=await fetcher(url,{...init,redirect:'manual',signal:AbortSignal.timeout(10000)});
  if(Number(res?.status)>=300&&Number(res?.status)<400){try{await res.body?.cancel();}catch{}throw Object.assign(new Error('redirect_refused'),{status:502,code:'upstream_redirect'});}
  return res;
};
const firebaseUrl=access=>access.collection.replace(/\/banned_apps$/,'/banned_users');

function granted(value){
  try {const a=JSON.parse(value);return Array.isArray(a)?availablePermissions.filter(p=>a.includes(p)):[];}
  catch{return [];}
}
export async function rolesFor(env,githubId){
  assert(idOk(githubId)&&idOk(env.ADMIN_GITHUB_ID),403,'not_allowed');
  const owner=githubId===env.ADMIN_GITHUB_ID;
  let permissions=[];
  if(enabled(env)){
    permissions=owner?[...availablePermissions]:granted((await env.ADS_DB.prepare('SELECT permissions FROM comment_managers WHERE github_id=?').bind(githubId).first())?.permissions);
    if(!validToken(env.COREFETCH_REVIEW_WRITE_TOKEN))permissions=permissions.filter(p=>p!=='comments.delete');
  }
  return {owner,permissions,githubId};
}
function can(actor,permission){
  return !!actor&&actor.permissions.includes(permission);
}
function requireModeration(env,actor){
  assert(enabled(env),503,'moderation_not_ready');
  assert(actor?.owner||actor?.permissions?.length,403,'not_allowed');
}
export async function fetchRoleTarget(env,fetcher,login){
  assert(enabled(env),503,'moderation_not_ready');
  assert(loginOk(login),400,'invalid_login');
  const data=await call(fetcher,'https://api.github.com/users/'+encodeURIComponent(login),{headers:ghHeaders()});
  assert(data.ok,data.status===404?404:502,'github_user_unavailable');
  const user=await data.json();
  assert(user?.type==='User'&&safeNumber(user.id)&&loginOk(user.login)&&user.login.toLowerCase()===login.toLowerCase(),400,'invalid_login');
  return {githubId:String(user.id),login:user.login};
}
export async function readManagers(env,actor){
  requireModeration(env,actor);assert(actor.owner,403,'owner_only');
  const {results}=await env.ADS_DB.prepare('SELECT github_id,login,permissions FROM comment_managers ORDER BY login COLLATE NOCASE LIMIT 201').all();
  return results.map(row=>({githubId:row.github_id,login:row.login,permissions:granted(row.permissions)}));
}
const audit=(db,actor,action,target,details='')=>db.prepare('INSERT INTO moderation_events(actor_id,action,target,created_at,details) VALUES(?,?,?,?,?)')
  .bind(actor.githubId,action,target,epoch(),details);
export async function setManager(env,actor,target,permissions){
  requireModeration(env,actor);assert(actor.owner,403,'owner_only');
  assert(idOk(target?.githubId)&&target.githubId!==env.ADMIN_GITHUB_ID,400,'invalid_manager');
  assert(Array.isArray(permissions)&&permissions.length<=availablePermissions.length&&permissions.every(p=>availablePermissions.includes(p)),400,'invalid_permissions');
  const normalized=availablePermissions.filter(p=>permissions.includes(p));
  const db=env.ADS_DB;
  if(normalized.length){
    assert(loginOk(target.login),400,'invalid_login');
    const existing=await db.prepare('SELECT github_id FROM comment_managers WHERE github_id=?').bind(target.githubId).first();
    if(!existing){const count=await db.prepare('SELECT COUNT(*) AS n FROM comment_managers').first();assert(count.n<200,409,'manager_limit');}
    const payload=JSON.stringify(normalized);
    await db.batch([db.prepare('INSERT INTO comment_managers(github_id,login,permissions) VALUES(?,?,?) ON CONFLICT(github_id) DO UPDATE SET login=excluded.login,permissions=excluded.permissions')
      .bind(target.githubId,target.login,payload),audit(db,actor,'manager_set',target.githubId,payload)]);
  }else{
    await db.batch([db.prepare('DELETE FROM comment_managers WHERE github_id=?').bind(target.githubId),audit(db,actor,'manager_remove',target.githubId)]);
  }
}
export async function commentStates(env,onlyIds=null){
  if(env.COREFETCH_MODERATION_ENABLED!=='true')return new Map();
  if(onlyIds){
    if(!onlyIds.length)return new Map();
    const {results}=await env.ADS_DB.prepare('SELECT comment_id,state FROM moderated_comments WHERE comment_id IN (SELECT value FROM json_each(?))').bind(JSON.stringify(onlyIds)).all();
    return new Map(results.map(row=>[row.comment_id,row.state]));
  }
  const {results}=await env.ADS_DB.prepare('SELECT comment_id,state FROM moderated_comments WHERE state IN (\'hidden\',\'deleted\') ORDER BY comment_id LIMIT 10001').all();
  assert(results.length<=10000,503,'moderation_limit');
  return new Map(results.map(row=>[row.comment_id,row.state]));
}
async function snapshot(env){
  const data=await env.ADS_DB.prepare('SELECT payload FROM admin_review_snapshot WHERE id=1').first();
  if(data)return JSON.parse(data.payload);
  // Safe bridge while the first fresh sync has not run yet.
  const old=await env.ADS_DB.prepare('SELECT payload FROM public_review_snapshot WHERE id=1').first();
  if(!old)return [];
  return Object.entries(JSON.parse(old.payload)).flatMap(([pkg,values])=>values.map(comment=>({comment,appTitle:pkg})));
}
async function userBans(env,fetcher,firebaseSession){
  const access=await firebaseSession(env,fetcher), values=[];
  let token='';
  for(let page=0;page<10;page++){
    const url=new URL(firebaseUrl(access));url.searchParams.set('pageSize','100');
    if(token)url.searchParams.set('pageToken',token);
    const result=await call(fetcher,url,{headers:access.headers});
    assert(result.ok,502,'firebase_unavailable');
    const payload=await result.json();
    for(const document of payload.documents||[]){
      const login=document.name?.split('/').at(-1),fields=document.fields||{};
      if(loginOk(login)&&(!fields.expiresAt?.timestampValue||Date.parse(fields.expiresAt.timestampValue)>epoch())){
        values.push({login,reason:fields.reason?.stringValue||'',expiresAt:fields.expiresAt?.timestampValue||null});
      }
    }
    token=payload.nextPageToken;
    if(!token)return values;
  }
  assert(false,503,'ban_limit');
}
export async function adminComments(env,actor,fetcher,firebaseSession,{view='all'}={}){
  requireModeration(env,actor);
  // The web panel requests one list at a time. The existing Android API keeps both.
  const [entries,states]=view==='banned'?[[],new Map()]:await Promise.all([snapshot(env),commentStates(env)]);
  const bans=view!=='comments'&&(actor.owner||can(actor,'users.ban')||can(actor,'users.unban'))?await userBans(env,fetcher,firebaseSession):[];
  return {entries:entries.filter(e=>states.get(e.comment.id)!=='deleted').map(e=>({...e,hidden:states.get(e.comment.id)==='hidden'})),bans};
}
export async function runModeration(env,actor,input,fetcher,firebaseSession){
  requireModeration(env,actor);
  const action=input?.action, permission=Object.hasOwn(actions,action)?actions[action]:null;
  assert(permission,400,'invalid_action');
  assert(can(actor,permission),403,'not_allowed');
  const db=env.ADS_DB;
  if(action==='ban'||action==='unban'){
    assert(loginOk(input.login),400,'invalid_login');
    const login=input.login.toLowerCase();
    const reason=typeof input.reason==='string'?input.reason.trim():'';
    const days=input.durationDays??null;
    assert(reason.length<=500&&(days==null||Number.isInteger(days)&&days>=1&&days<=3650),400,'invalid_ban');
    if(action==='ban'){
      assert(login!=='elhizazi1',400,'cannot_ban_owner');
      const target=await fetchRoleTarget(env,fetcher,login);
      assert(target.githubId!==env.ADMIN_GITHUB_ID,400,'cannot_ban_owner');
      const manager=await db.prepare('SELECT github_id FROM comment_managers WHERE github_id=?').bind(target.githubId).first();
      assert(actor.owner||!manager,403,'cannot_ban_manager');
    }
    const access=await firebaseSession(env,fetcher);
    const dest=firebaseUrl(access)+'/'+encodeURIComponent(login);
    const fields={
      bannedAt:{timestampValue:new Date().toISOString()},bannedBy:{stringValue:'github:'+actor.githubId},reason:{stringValue:reason}
    };
    if(days!=null)fields.expiresAt={timestampValue:new Date(epoch()+days*86400000).toISOString()};
    const upstream=await call(fetcher,dest,action==='ban'?{method:'PATCH',headers:{...access.headers,'Content-Type':'application/json'},body:JSON.stringify({fields})}:{method:'DELETE',headers:access.headers});
    assert(upstream.ok||(action==='unban'&&upstream.status===404),502,'firebase_action_failed');
    await audit(db,actor,action,login).run();
    return {ok:true};
  }
  const commentId=input.commentId;
  assert(safeNumber(commentId),400,'invalid_comment');
  const prior=await db.prepare('SELECT state FROM moderated_comments WHERE comment_id=?').bind(commentId).first();
  assert(prior?.state!=='deleted',409,'comment_deleted');
  if(action==='restore'){
    assert(prior?.state==='hidden',409,'not_hidden');
    await db.batch([db.prepare("DELETE FROM moderated_comments WHERE comment_id=? AND state='hidden'").bind(commentId),audit(db,actor,action,String(commentId))]);
    return {ok:true};
  }
  const entries=await snapshot(env);
  assert(entries.some(v=>v.comment.id===commentId),404,'comment_not_found');
  if(action==='delete'){
    const result=await call(fetcher,central+'/issues/comments/'+commentId,{method:'DELETE',headers:ghHeaders(env.COREFETCH_REVIEW_WRITE_TOKEN)});
    assert(result.status===204,502,'github_delete_failed');
  }
  const state=action==='delete'?'deleted':'hidden';
  await db.batch([db.prepare("INSERT INTO moderated_comments(comment_id,state,updated_at) VALUES(?,?,?) ON CONFLICT(comment_id) DO UPDATE SET state=excluded.state,updated_at=excluded.updated_at WHERE moderated_comments.state<>'deleted'")
    .bind(commentId,state,epoch()),audit(db,actor,action,String(commentId))]);
  return {ok:true};
}
export const isModerationRoute=path=>['me','comments','action','hidden'].some(key=>path===prefix+key);
export function makeModerationApi(firebaseSession,fetcher=(...args)=>fetch(...args)){
  return async(req,env)=>{
    const path=new URL(req.url).pathname;
    if(req.method!==(path===prefix+'action'?'POST':'GET'))return response({error:'method_not_allowed'},405);
    try{
      if(path===prefix+'hidden')return response({ids:[...(await commentStates(env)).keys()]});
      assert(enabled(env),503,'moderation_not_ready');
      const header=req.headers.get('Authorization')||'',token=header.startsWith('Bearer ')?header.slice(7):'';
      assert(validToken(token),401,'authentication_required');
      const res=await call(fetcher,'https://api.github.com/user',{headers:ghHeaders(token)});
      assert(res.ok,res.status===401?401:502,'github_identity_unavailable');
      const user=await res.json();
      assert(user?.type==='User'&&safeNumber(user.id)&&loginOk(user.login),401,'authentication_required');
      const actor=await rolesFor(env,String(user.id));
      if(path===prefix+'me')return response({owner:actor.owner,permissions:actor.permissions});
      requireModeration(env,actor);
      if(path===prefix+'comments')return response(await adminComments(env,actor,fetcher,firebaseSession));
      assert(/^application\/json(?:;|$)/i.test(req.headers.get('Content-Type')||''),415,'invalid_content_type');
      const length=Number(req.headers.get('Content-Length')||0);
      assert(length<=4096,413,'request_too_large');
      // Bound chunked bodies as well; do not rely on Content-Length to limit reads.
      const reader=req.body?.getReader();assert(reader,400,'invalid_payload');
      const decoder=new TextDecoder();let raw='',bytes=0;
      while(true){const {done,value}=await reader.read();if(done)break;
        bytes+=value.byteLength;if(bytes>4096){await reader.cancel();assert(false,413,'request_too_large');}
        raw+=decoder.decode(value,{stream:true});}
      raw+=decoder.decode();
      let input;try{input=JSON.parse(raw);}catch{assert(false,400,'invalid_payload');}
      return response(await runModeration(env,actor,input,fetcher,firebaseSession));
    }catch(error){
      // Reason only (never tokens): lets Observability show why a request failed.
      console.warn('CoreFetch moderation failure:',error?.code||((error?.name||'Error')+': '+String(error?.message||'').slice(0,120)),error?.status||'');
      return response({error:error.code||'moderation_unavailable'},error.status||503);}
  };
}
