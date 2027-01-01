import {panelTemplate,panelCss,panelJs,panelTheme} from './corefetch-panel-assets.mjs';
import candidates from './corefetch-ad-candidates.mjs';
import {form,signFirebaseCustomToken} from './corefetch-auth.mjs';
import {rolesFor,fetchRoleTarget,readManagers,setManager,adminComments,runModeration,availablePermissions} from './corefetch-moderation.mjs';

const canonicalWorker='https://corefetch.siwane.workers.dev';
const customOrigin='https://corefetch.siwane.xyz';
export const verifiedAdminOrigin='https://corefetch-catalog.siwane.workers.dev';
export const isolatedAdminOrigin=env=>env.COREFETCH_ADMIN_ORIGIN===verifiedAdminOrigin?verifiedAdminOrigin:null;
const panelOrigins=new Set([canonicalWorker,customOrigin]);
// A separately named Worker (for example a clean rebuild) may serve the panel from its own workers.dev address,
// but only when the owner sets PANEL_ORIGIN to exactly that address.
const ownWorker=/^https:\/\/[a-z0-9][a-z0-9-]{0,62}\.[a-z0-9][a-z0-9-]{0,62}\.workers\.dev$/;
const allowedOrigin=(origin,env)=>(origin===isolatedAdminOrigin(env)&&env.COREFETCH_ADMIN_ISOLATED==='true')||panelOrigins.has(origin)||(origin===String(env.PANEL_ORIGIN||'')&&ownWorker.test(origin));
const root='/panelads', api='/api/ads', session='__Host-cf-ads-session', flow='__Host-cf-ads-flow';
const managerPath=root+'/managers', commentPath=root+'/comments';
const oauthHandoffScript=root+'/assets/oauth-handoff.js';
const panelAssets=new Map([
  [oauthHandoffScript,["'use strict';const link=document.getElementById('oauth-continue');if(link)location.replace(link.href);",'text/javascript; charset=utf-8']],
  [root+'/assets/panel.css',[panelCss,'text/css; charset=utf-8']],
  [root+'/assets/panel.js',[panelJs,'text/javascript; charset=utf-8']],
  [root+'/assets/theme.js',[panelTheme,'text/javascript; charset=utf-8']]
]);
const routes=new Set([...panelAssets.keys(),root,root+'/login',root+'/callback',root+'/logout',root+'/decision',root+'/bans',root+'/unban',commentPath,commentPath+'/action',managerPath,managerPath+'/action',api]);
const posts=new Set([root+'/logout',root+'/decision',root+'/unban',commentPath+'/action',managerPath+'/action']);
export const isPanelRoute=path=>routes.has(path);
const epoch=()=>Math.floor(Date.now()/1000);
const base64=bytes=>btoa(String.fromCharCode(...bytes)).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'');
const random=()=>base64(crypto.getRandomValues(new Uint8Array(32)));
const hash=async s=>base64(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))));
const keyPattern=/^[A-Za-z0-9_-]{43}$/;
const cookie=(name,value,age)=>`${name}=${value}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=${age}`;
const findCookie=(req,name)=>(req.headers.get('cookie')||'').split(';').map(x=>x.trim()).find(x=>x.startsWith(name+'='))?.slice(name.length+1);
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const security={
  'Cache-Control':'no-store',
  'Content-Security-Policy':"default-src 'none'; style-src 'self'; script-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
  'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
};
const en={
  "التعليقات": "Comments",
  "المديرون": "Managers",
  "تعليق": "Comment",
  "مستخدم GitHub": "GitHub user",
  "إدارة التعليقات": "Comment moderation",
  "إدارة المديرين": "Manager administration",
  "المستخدمون المحظورون": "Banned users",
  "إخفاء التعليقات وإظهارها": "Hide and restore comments",
  "حذف التعليقات نهائيًا": "Permanently delete comments",
  "حظر المستخدمين": "Ban users",
  "رفع حظر المستخدمين": "Unban users",
  "إخفاء التعليق": "Hide comment",
  "إظهار التعليق": "Restore comment",
  "حذف نهائي": "Delete permanently",
  "حظر المستخدم": "Ban user",
  "تم حفظ التغيير.": "Change saved.",
  "سيُحذف التعليق نهائيًا من GitHub. هل تريد المتابعة؟": "This permanently deletes the comment from GitHub. Continue?",
  "مخفي": "Hidden",
  "حظر مستخدم من التعليق": "Ban a user from commenting",
  "اسم مستخدم GitHub": "GitHub username",
  "المدة بالأيام (اختياري)": "Duration in days (optional)",
  "هل تريد حظر هذا المستخدم من التعليق؟": "Ban this user from commenting?",
  "لا توجد عناصر في هذه القائمة.": "There are no items in this list.",
  "إضافة مدير": "Add a manager",
  "حفظ الصلاحيات": "Save permissions",
  "إزالة المدير": "Remove manager",
  "هل تريد إزالة جميع صلاحيات هذا المدير؟": "Remove all permissions for this manager?",
  "لا يوجد مديرون مضافون.": "No managers have been added.",
  "طلب الإدارة غير صالح": "Invalid moderation request",
  "لم يُعثر على العنصر المطلوب": "The requested item was not found",
  "تغيّر العنصر؛ أعد تحميل الصفحة": "The item changed; reload this page",
  "تعذّرت العملية؛ حاول مرة أخرى": "The operation failed; try again",
  "الدخول للفريق الإداري فقط": "Moderation team access only",
  "سجّل الدخول بحساب GitHub المخوّل لك.": "Sign in with your authorized GitHub account.",
  "أقسام الإدارة": "Administration sections",
  "الإعلانات": "Ads",
  "التطبيقات المحظورة": "Banned apps",
  "تسجيل الخروج": "Sign out",
  "لوحة الإدارة": "Admin console",
  "إدارة المتجر": "Store administration",
  "الدخول للمشرف فقط": "Administrator access only",
  "سجّل الدخول لحفظ القرارات وإدارة التطبيقات المحظورة.": "Sign in to save decisions and manage banned apps.",
  "المتابعة عبر GitHub": "Continue with GitHub",
  "جارٍ حفظ القرار…": "Saving decision…",
  "تعذّر تأكيد نتيجة الطلب.": "Could not confirm the result.",
  "العودة إلى لوحة الإدارة": "Back to admin console",
  "محظور": "Banned",
  "سبب الحظر": "Reason for ban",
  "لا يوجد سبب مسجّل": "No reason recorded",
  "ينتهي:": "Expires:",
  "حظر غير محدد المدة": "No expiry",
  "هل تريد رفع الحظر عن هذا التطبيق؟": "Remove the ban for this app?",
  "جارٍ رفع الحظر…": "Removing ban…",
  "رفع الحظر": "Remove ban",
  "لا توجد تطبيقات محظورة في هذه الصفحة.": "No banned apps on this page.",
  "عند حظر تطبيق جديد سيظهر هنا مع سبب الحظر.": "Newly banned apps will appear here with the reason.",
  "راجع سبب الحظر وارفعه عند الحاجة، حتى لو لم يعد التطبيق ظاهراً في المتجر.": "Review and remove bans here, even when the app is no longer visible in the store.",
  "راجع مقترحات المطورين قبل النشر. تغيير الصورة أو الوجهة يعيد الإعلان إلى المراجعة.": "Review developer submissions before publishing. Changing the image or destination sends the ad back for review.",
  "قائمة التطبيقات المحظورة": "Banned apps list",
  "مراجعة الإعلانات": "Ad review",
  "الكل": "All",
  "قيد المراجعة": "Pending",
  "منشور": "Published",
  "موقوف": "Stopped",
  "تم قبول الإعلان. يُعرض الآن في التطبيق.": "Ad approved. It is now visible in the app.",
  "تم حفظ القرار. لن يُعرض هذا الإعلان في التطبيق.": "Decision saved. This ad is not visible in the app.",
  "الموضع:": "Placement:",
  "أعلى تفاصيل التطبيق": "Top of app details",
  "أسفل تفاصيل التطبيق": "Bottom of app details",
  "معاينة الصورة ↗": "Preview image ↗",
  "فتح الوجهة ↗": "Open destination ↗",
  "تم القبول": "Approved",
  "قبول الإعلان": "Approve ad",
  "إيقاف النشر": "Stop publishing",
  "تم الإيقاف": "Stopped",
  "رفض الإعلان": "Reject ad",
  "تصفية الإعلانات": "Filter ads",
  "قائمة الإعلانات": "Ads list",
  "لا توجد إعلانات في هذه الحالة.": "No ads in this view.",
  "جرّب اختيار حالة أخرى لعرض بقية المقترحات.": "Try another status to see more submissions.",
  "تعذّر تحميل التطبيقات المحظورة": "Could not load banned apps",
  "رمز التشخيص:": "Diagnostic code:",
  "إعادة المحاولة": "Try again",
  "غير مسموح": "Not allowed",
  "لوحة إدارة CoreFetch": "CoreFetch admin console",
  "انتهت محاولة الدخول؛ حاول من جديد": "This sign-in attempt expired. Try again.",
  "تعذّر الدخول عبر GitHub": "Could not sign in with GitHub",
  "هذا الحساب ليس حساب المشرف": "This account does not have admin access.",
  "يلزم تسجيل الدخول": "Sign-in required",
  "الطلب غير مسموح": "Request not allowed",
  "طلب رفع الحظر غير صالح": "Invalid unban request",
  "الإعلان غير موجود في الفهرس الحالي": "Ad not found in the current catalog",
  "الخدمة غير متاحة الآن؛ تحقق من الإعدادات": "Service unavailable. Check the settings.",
  "المظهر": "Appearance",
  "النظام": "System",
  "فاتح": "Light",
  "غامق": "Dark",
  "اللغة": "Language",
  "لوحة الإدارة غير مهيّأة": "Admin console is not configured.",
  "الطلب لا يطابق عنوان اللوحة": "Request does not match the admin console address.",
  "السابق": "Previous",
  "التالي": "Next",
  "الأولى": "First",
  "بحث بالاسم أو باسم الحزمة": "Search by name or package",
  "بحث": "Search",
  "ترقيم الصفحات": "Pagination",
  "الصفحة": "Page",
  "عرض": "Showing",
  "من": "of"
};
// A single pass prevents the template from re-interpreting developer-provided text.
const renderPanelTemplate=values=>panelTemplate.replace(/\{\{([a-zA-Z]+)\}\}/g,
  (_,key)=>Object.hasOwn(values,key)?values[key]:'');
const translate=lang=>value=>lang==='en'?(en[value]??value):value;
const logout=(csrf,t)=>`<form class="inline-form" action="/panelads/logout" method="post">${input('csrf',csrf)}<button class="quiet">${t('تسجيل الخروج')}</button></form>`;
const panelIcon=paths=>`<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${paths}"/></svg>`;
const nav=(current,t,owner,moderationEnabled)=>{
  const item=(key,href,label,paths)=>`<a href="${href}"${current===key?' aria-current="page"':''}><span class="tab-icon">${panelIcon(paths)}</span><span class="tab-label">${t(label)}</span></a>`;
  return `<nav class="tabs" aria-label="${t('أقسام الإدارة')}">
    ${owner?item('ads',root,'الإعلانات','M4 11v2a2 2 0 0 0 2 2h3l7 4V5l-7 4H6a2 2 0 0 0-2 2Zm4 4 2 5m9-11 2-1m-2 7 2 1')+item('bans',root+'/bans','التطبيقات المحظورة','M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM6 6l12 12'):''}
    ${moderationEnabled?item('comments',commentPath,'التعليقات','M20 11.5a6.5 6.5 0 0 1-6.5 6.5H10l-4 3v-4a6.5 6.5 0 0 1 3.5-12h4a6.5 6.5 0 0 1 6.5 6.5ZM8.5 10h7m-7 3h5'):''}
    ${owner&&moderationEnabled?item('managers',managerPath,'المديرون','M12 3 5 6v5c0 4.2 3 7.8 7 10 4-2.2 7-5.8 7-10V6l-7-3Zm-3 9 2 2 4-4'):''}</nav>`;
};
const signIn=(t,assetOrigin)=>`<section class="empty"><b>${t('الدخول للفريق الإداري فقط')}</b><p>${t('سجّل الدخول بحساب GitHub المخوّل لك.')}</p><p><a class="button" href="${assetOrigin}/panelads/login">${t('المتابعة عبر GitHub')}</a></p></section>`;
function html(title,body,status=200,{section='',subtitle='',csrf,lang='ar',localeCookie='',switchUrl='/panelads?lang=en',owner=true,moderationEnabled=false,assetOrigin=''}={}) {
  const t=translate(lang);
  const prefs=`<div class="preferences"><div class="toolbar-controls">
    <label class="tool theme-label" for="theme-choice">
      <svg class="tool-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/></svg>
      <span class="visually-hidden">${t('المظهر')}</span>
      <select id="theme-choice"><option value="system">${t('النظام')}</option><option value="light">${t('فاتح')}</option><option value="dark">${t('غامق')}</option></select>
      <svg class="tool-chevron" aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m4 6 4 4 4-4"/></svg>
    </label>
    <a class="tool locale" href="${escape(switchUrl)}" aria-label="${t('اللغة')}: ${lang==='ar'?'English':'العربية'}" lang="${lang==='ar'?'en':'ar'}">
      <svg class="tool-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/></svg>
      <bdi>${lang==='ar'?'English':'العربية'}</bdi>
    </a>
  </div>${csrf?logout(csrf,t):''}</div>`;
  const headers={...security,'Content-Type':'text/html; charset=utf-8','Content-Language':lang};
  if(assetOrigin===canonicalWorker){
    // A public custom-domain front door may preserve its address while serving the Worker landing page.
    headers['Content-Security-Policy']=security['Content-Security-Policy']
       .replace("style-src 'self'","style-src 'self' "+canonicalWorker)
       .replace("script-src 'self'","script-src 'self' "+canonicalWorker);
  }
  if(localeCookie)headers['Set-Cookie']=localeCookie;
  const markup=renderPanelTemplate({assetOrigin,lang,direction:lang==='en'?'ltr':'rtl',title:escape(t(title)),
    consoleLabel:escape(t('لوحة الإدارة')),preferences:prefs,eyebrow:escape(t('إدارة المتجر')),
    subtitle:subtitle?'<p>'+escape(t(subtitle))+'</p>':'',
    navigation:section?nav(section,t,owner,moderationEnabled):'<div class="hero-gap"></div>',body});
  return new Response(markup,{status,headers});
}
function redirect(location,cookies=[]) {
  const headers=new Headers({...security,Location:location});
  for(const c of cookies)headers.append('Set-Cookie',c);
  return new Response(null,{status:303,headers});
}
function oauthHandoff(destination,cookies,lang,{isLogin=false,isLogout=false}={}) {
  const to=new URL(destination,customOrigin);
  const trusted=isLogin
    ? to.origin==='https://github.com'&&to.pathname==='/login/oauth/authorize'
    : to.origin===customOrigin&&[root,commentPath].includes(to.pathname)&&!to.search;
  if(!trusted||to.username||to.password||to.hash)return new Response(null,{status:400,headers:security});
  // Do not send a 3xx through the vanity-domain proxy, which can follow it server-side.
  // This first-party response stores the cookies before the browser navigates itself.
  const headers=new Headers({...security,'Content-Type':'text/html; charset=utf-8','Content-Language':lang});
  for(const c of cookies)headers.append('Set-Cookie',c);
  const text=lang==='en'?(isLogin?'Continue to GitHub':isLogout?'Return to sign-in':'Open the admin panel')
    :(isLogin?'المتابعة عبر GitHub':isLogout?'العودة إلى تسجيل الدخول':'فتح لوحة الإدارة');
  const status=lang==='en'?(isLogin?'Opening GitHub…':isLogout?'Signed out':'Opening the admin panel…')
    :(isLogin?'جارٍ فتح GitHub…':isLogout?'تم تسجيل الخروج':'جارٍ فتح لوحة الإدارة…');
  return new Response(`<!doctype html><html class="handoff-page" lang="${lang}" dir="${lang==='en'?'ltr':'rtl'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><title>${text} · CoreFetch</title><script src="${root}/assets/theme.js"></script><link rel="stylesheet" href="${root}/assets/panel.css"><script defer src="${oauthHandoffScript}"></script></head><body><main class="handoff-shell"><section class="handoff-card" aria-labelledby="handoff-status"><span class="mark">${panelIcon('M12 3 5 6v5c0 4.2 3 7.8 7 10 4-2.2 7-5.8 7-10V6l-7-3Zm-3 9 2 2 4-4')}</span><bdi class="handoff-brand" dir="ltr">CoreFetch</bdi><p id="handoff-status" role="status">${status}</p><a id="oauth-continue" href="${escape(to.href)}" class="button quiet" rel="noreferrer">${text}</a></section></main></body></html>`,{headers});
}

const response=(body,status=200)=>Response.json(body,{status,headers:security});
const input=(key,value)=>`<input type="hidden" name="${key}" value="${escape(value)}">`;
async function bounded(fetcher,url,init={}) {
  const res=await fetcher(url,{...init,redirect:'manual',signal:AbortSignal.timeout(10000)});
  if(!res.ok)throw new Error('Upstream request failed');
  return res;
}
async function adItems(rows) {
  const found=[];
  for (const app of rows) for(const ad of app.ads) {
    const key=await hash(JSON.stringify([app.package,app.repo,ad.position,ad.image_url,ad.target_url]));
    found.push({...ad,key,package:app.package,name:app.name,repo:app.repo});
  }
  return found;
}
const adKeys=async(db,items)=>{
  const out=new Map();
  // Keep statements within D1 bind limits, and select current proposals only.
  for(let i=0;i<items.length;i+=60) {
    const keys=items.slice(i,i+60).map(x=>x.key);
    const {results}=await db.prepare('SELECT ad_key,decision FROM ad_decisions WHERE ad_key IN ('+keys.map(()=>'?').join(',')+')').bind(...keys).all();
    for(const row of results)out.set(row.ad_key,row.decision);
  }
  return out;
};
class FirebasePanelError extends Error {}
async function firebaseRequest(fetcher,url,init,stage) {
  let res;
  try {
    res=await fetcher(url,{...init,redirect:'manual',signal:AbortSignal.timeout(10000)});
  } catch {
    throw new FirebasePanelError(stage+'-NETWORK');
  }
  if(!res.ok)throw new FirebasePanelError(stage+'-HTTP-'+res.status);
  try {return await res.json();}
  catch {throw new FirebasePanelError(stage+'-RESPONSE');}
}
export async function firebaseSession(env,fetcher) {
  if(!/^[a-z][a-z0-9-]{4,62}$/.test(env.FIREBASE_PROJECT_ID||''))throw new FirebasePanelError('FB-PROJECT-ID');
  if(!/^[A-Za-z0-9_-]{12,120}$/.test(env.FIREBASE_WEB_API_KEY||''))throw new FirebasePanelError('FB-WEB-KEY');
  if(!env.FIREBASE_CLIENT_EMAIL||!env.FIREBASE_PRIVATE_KEY)throw new FirebasePanelError('FB-SIGNING-CONFIG');
  const uid='gh_elhizazi1';
  let token;
  try {token=await signFirebaseCustomToken(env,uid,'elhizazi1',epoch());}
  catch {throw new FirebasePanelError('FB-SIGNING-KEY');}
  const url='https://identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key='+env.FIREBASE_WEB_API_KEY;
  const user=await firebaseRequest(fetcher,url,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({token,returnSecureToken:true})},'FB-AUTH');
  const idToken=user?.idToken;
  let claims;
  // The token comes directly from Google over HTTPS. These are consistency checks;
  // Firestore verifies its signature and enforces the existing Security Rules.
  try {
    if(typeof idToken!=='string'||idToken.length>8192||!/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(idToken))throw new Error();
    claims=JSON.parse(atob(idToken.split('.')[1].replace(/-/g,'+').replace(/_/g,'/')));
  } catch {throw new FirebasePanelError('FB-AUTH-TOKEN');}
  const project=env.FIREBASE_PROJECT_ID;
  if(claims?.sub!==uid||claims.aud!==project||claims.iss!=='https://securetoken.google.com/'+project)
    throw new FirebasePanelError('FB-AUTH-IDENTITY');
  return {headers:{Authorization:'Bearer '+idToken},collection:`https://firestore.googleapis.com/v1/projects/${project}/databases/(default)/documents/banned_apps`};
}
const docId=/^[A-Za-z0-9_.:#~-]{1,600}$/;
const timeStamp=/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z$/;
async function bansPage(env,fetcher,params,csrf,render,t) {
  const {collection,headers}=await firebaseSession(env,fetcher);
  const url=new URL(collection);url.searchParams.set('pageSize','20');
  const cursors=params.getAll('page').slice(0,14).filter(token=>/^[A-Za-z0-9_+=/-]{1,512}$/.test(token));
  const pageToken=cursors.at(-1);
  if(pageToken)url.searchParams.set('pageToken',pageToken);
  const result=await firebaseRequest(fetcher,url,{headers},'FB-FIRESTORE');
  const rows=(result.documents||[]).map(doc=>{
    const id=doc.name?.split('/').at(-1);
    if(!docId.test(id||'') || !timeStamp.test(doc.updateTime||''))return '';
    const fields=doc.fields||{};
    const expires=fields.expiresAt?.timestampValue;
    return `<article>
    <header class="card-title"><div class="identity"><h2>${escape(fields.appName?.stringValue||fields.appId?.stringValue||id)}</h2>
    <small><bdi dir="ltr">${escape(fields.packageName?.stringValue||fields.appId?.stringValue||id)}</bdi></small></div>
    <span class="badge rejected">${t('محظور')}</span></header>
    <p class="ban-reason"><b>${t('سبب الحظر')}</b>${escape(fields.reason?.stringValue||t('لا يوجد سبب مسجّل'))}</p>
    <p class="meta">${expires?t('ينتهي:')+' <bdi dir="ltr">'+escape(expires)+'</bdi>':t('حظر غير محدد المدة')}</p>
    <form class="actions" action="/panelads/unban" method="post" data-review-form data-confirm="${t('هل تريد رفع الحظر عن هذا التطبيق؟')}" data-progress="${t('جارٍ رفع الحظر…')}">
      ${input('csrf',csrf)}${input('id',id)}${input('version',doc.updateTime)}
      <button class="secondary">${t('رفع الحظر')}</button><small class="save-status" role="status" data-save-status></small>
    </form></article>`;
  }).join('');
  const bansLink=list=>root+'/bans'+(list.length?'?'+new URLSearchParams(list.map(token=>['page',token])).toString():'');
  const nextToken=typeof result.nextPageToken==='string'&&/^[A-Za-z0-9_+=/-]{1,512}$/.test(result.nextPageToken)?result.nextPageToken:null;
  const prev=cursors.length?`<a class="button quiet" href="${escape(bansLink(cursors.slice(0,-1)))}">${t('السابق')}</a>`:'';
  const next=nextToken?`<a class="button quiet" href="${escape(bansLink(cursors.length<14?[...cursors,nextToken]:[nextToken]))}">${t('التالي')}</a>`:'';
  const pager=prev||next?`<nav class="pager" aria-label="${t('ترقيم الصفحات')}">${prev}${next}</nav>`:'';
  return render('التطبيقات المحظورة',`<section class="cards" aria-label="${t('قائمة التطبيقات المحظورة')}">`+
    (rows||`<div class="empty"><b>${t('لا توجد تطبيقات محظورة في هذه الصفحة.')}</b><p>${t('عند حظر تطبيق جديد سيظهر هنا مع سبب الحظر.')}</p></div>`)+
    '</section>'+pager,200,{section:'bans',csrf,
      subtitle:'راجع سبب الحظر وارفعه عند الحاجة، حتى لو لم يعد التطبيق ظاهراً في المتجر.'});
}

const moderationPermissions=Object.freeze({'comments.hide':'إخفاء التعليقات وإظهارها','comments.delete':'حذف التعليقات نهائيًا',
  'users.ban':'حظر المستخدمين','users.unban':'رفع حظر المستخدمين'});
const moderationActions=Object.freeze({hide:'إخفاء التعليق',restore:'إظهار التعليق',delete:'حذف نهائي',ban:'حظر المستخدم',unban:'رفع الحظر'});
const loginPattern=/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;
const idPattern=/^[1-9][0-9]{0,15}$/;
const can=(actor,permission)=>actor.permissions.includes(permission);
const singleField=(params,key)=>{
  const values=params.getAll(key);
  return values.length===1?values[0]:null;
};
const pageNumber=value=>{const n=Number(value);return Number.isSafeInteger(n)&&n>0?n:1;};
const permissionLabel=(permission,t)=>t(moderationPermissions[permission]);
const moderationError=(err,fail)=>{
  const status=[400,401,403,404,409,429,502,503].includes(err?.status)?err.status:503;
  return fail(status===400?'طلب الإدارة غير صالح':status===403?'الطلب غير مسموح':
    status===404?'لم يُعثر على العنصر المطلوب':status===409?'تغيّر العنصر؛ أعد تحميل الصفحة':'تعذّرت العملية؛ حاول مرة أخرى',status);
};
function pageList(items,requested,href,t){
  const last=Math.max(1,Math.ceil(items.length/20)),page=Math.min(last,pageNumber(requested));
  return {items:items.slice((page-1)*20,page*20),page,pager:last>1?'<nav class="pager" aria-label="'+t('ترقيم الصفحات')+'">'+
    (page>1?'<a class="button quiet" href="'+escape(href(page-1))+'">'+t('السابق')+'</a>':'')+
    '<p class="meta">'+t('الصفحة')+' <bdi>'+page+' / '+last+'</bdi></p>'+
    (page<last?'<a class="button quiet" href="'+escape(href(page+1))+'">'+t('التالي')+'</a>':'')+'</nav>':''};
}
function confirmedForm(path,csrf,t,body,confirm=''){
  return `<form class="actions" method="post" action="${escape(path)}" data-review-form
    data-progress="${escape(t('جارٍ حفظ القرار…'))}"${confirm?' data-confirm="'+escape(t(confirm))+'"':''}>
    ${input('csrf',csrf)}${body}<small class="save-status" role="status" data-save-status></small></form>`;
}
function moderationFeedback(params,t){
  return params.get('saved')==='1'?'<p class="saved" role="status">'+t('تم حفظ التغيير.')+'</p>':'';
}
function moderationCommentsPage(result,actor,params,csrf,t){
  const section=params.get('view')==='banned'?'banned':'comments';
  const q=(params.get('q')||'').trim().slice(0,100);
  const matches=entry=>!q||entry.toLocaleLowerCase().includes(q.toLocaleLowerCase());
  const comments=Array.isArray(result.entries)?result.entries:[];
  const bans=Array.isArray(result.bans)?result.bans:[];
  const list=section==='banned'?bans.filter(b=>matches(String(b?.login||''))):
    comments.filter(e=>matches([e?.appTitle,e?.comment?.body,e?.comment?.user?.login].filter(Boolean).join(' ')));
  const listUrl=(view,page=1)=>{
    const search=new URLSearchParams();
    if(view==='banned')search.set('view','banned');
    if(q)search.set('q',q);
    if(page>1)search.set('page',String(page));
    return commentPath+(search.size?'?'+search:'');
  };
  const paging=pageList(list,params.get('page'),page=>listUrl(section,page),t);
  const pageInputs=()=> input('view',section)+input('page',paging.page)+input('q',q);
  const actionForm=(action,{id,login}={})=>
    confirmedForm(commentPath+'/action',csrf,t,pageInputs()+input('action',action)+
      (id?input('commentId',id):input('login',login))+
      `<button${action==='delete'?' class="secondary"':''}>${t(moderationActions[action])}</button>`,
    action==='delete'?'سيُحذف التعليق نهائيًا من GitHub. هل تريد المتابعة؟':'');
  const cards=section==='banned'?paging.items.map(entry=>{
    const login=String(entry?.login||'');
    if(!loginPattern.test(login))return '';
    return `<article><header class="card-title"><div class="identity"><h2><bdi>${escape(login)}</bdi></h2></div></header>
      <p class="ban-reason"><b>${t('سبب الحظر')}</b>${escape(entry.reason||t('لا يوجد سبب مسجّل'))}</p>
      ${can(actor,'users.unban')?actionForm('unban',{login}):''}</article>`;
  }).join(''):paging.items.map(entry=>{
    const c=entry?.comment;
    if(!Number.isSafeInteger(c?.id)||c.id<1)return '';
    const login=String(c.user?.login||''), id=c.id;
    return `<article id="comment-${id}"><header class="card-title"><div class="identity">
        <h2 dir="auto">${escape(entry.appTitle||t('تعليق'))}</h2><small><bdi>${escape(login||t('مستخدم GitHub'))}</bdi></small>
      </div>${entry.hidden?'<span class="badge rejected">'+t('مخفي')+'</span>':''}</header>
      <p dir="auto">${escape(String(c.body||'').slice(0,1200))}</p>
      ${can(actor,'comments.hide')?actionForm(entry.hidden?'restore':'hide',{id}):''}
      ${can(actor,'comments.delete')?actionForm('delete',{id}):''}
      ${can(actor,'users.ban')&&loginPattern.test(login)?
        '<div class="card-links"><a href="'+commentPath+'?'+escape(new URLSearchParams({view:'banned',subject:login}).toString())+'#ban-user">'+t('حظر المستخدم')+'</a></div>':''}
      </article>`;
  }).join('');
  const subject=params.get('subject')||'';
  const ban=section==='banned'&&can(actor,'users.ban')?`<section class="cards moderation-editor"><article id="ban-user">
    <header class="card-title"><div class="identity"><h2>${t('حظر مستخدم من التعليق')}</h2></div></header>
    ${confirmedForm(commentPath+'/action',csrf,t,pageInputs()+input('action','ban')+
      `<label>${t('اسم مستخدم GitHub')} <input required dir="ltr" name="login" maxlength="39" autocomplete="off" autocapitalize="none" spellcheck="false" value="${escape(loginPattern.test(subject)?subject:'')}"></label>
      <label>${t('سبب الحظر')} <input name="reason" maxlength="300"></label>
      <label>${t('المدة بالأيام (اختياري)')} <input name="durationDays" type="number" step="1" min="1" max="365"></label>
      <button>${t('حظر المستخدم')}</button>`,'هل تريد حظر هذا المستخدم من التعليق؟')}
  </article></section>`:'';
  const filters=`<div class="filters moderation-filters">
    <a class="filter" href="${escape(listUrl('comments'))}"${section==='comments'?' aria-current="page"':''}>${t('التعليقات')} <bdi>${section==='comments'?comments.length:'–'}</bdi></a>
    <a class="filter" href="${escape(listUrl('banned'))}"${section==='banned'?' aria-current="page"':''}>${t('المستخدمون المحظورون')} <bdi>${section==='banned'?bans.length:'–'}</bdi></a></div>`;
  return moderationFeedback(params,t)+filters+`<form class="search" action="${commentPath}" method="get">
    ${section==='banned'?input('view','banned'):''}<input type="search" name="q" aria-label="${t('بحث')}" placeholder="${t('بحث')}" value="${escape(q)}" maxlength="100"><button class="quiet">${t('بحث')}</button></form>`+
    ban+`<section class="cards">${cards||'<div class="empty"><b>'+t('لا توجد عناصر في هذه القائمة.')+'</b></div>'}</section>`+paging.pager;
}
function managersPage(rows,params,csrf,t){
  const paging=pageList(rows,params.get('page'),page=>managerPath+'?page='+page,t);
  const checks=values=>availablePermissions.map(permission=>
    `<label><input type="checkbox" name="permission" value="${escape(permission)}"${values.includes(permission)?' checked':''}> ${escape(permissionLabel(permission,t))}</label>`).join('');
  const actions=(action,extra)=>input('action',action)+input('page',paging.page)+extra;
  const grant=`<section class="cards moderation-editor"><article><header class="card-title"><div class="identity"><h2>${t('إضافة مدير')}</h2></div></header>
    ${confirmedForm(managerPath+'/action',csrf,t,actions('grant',
      `<label>${t('اسم مستخدم GitHub')} <input required dir="ltr" name="login" maxlength="39" autocomplete="off" autocapitalize="none" spellcheck="false"></label>
        <div class="permission-grid">${checks([])}</div><button>${t('حفظ الصلاحيات')}</button>`))}</article></section>`;
  const list=paging.items.map(row=>{
    if(!idPattern.test(String(row.githubId)))return '';
    const target=input('githubId',row.githubId);
    const permissions=Array.isArray(row.permissions)?row.permissions:[];
    return `<article><header class="card-title"><div class="identity"><h2><bdi>${escape(row.login)}</bdi></h2>
      <small><bdi>${escape(row.githubId)}</bdi></small></div></header>
      ${confirmedForm(managerPath+'/action',csrf,t,actions('update',target+'<div class="permission-grid">'+checks(permissions)+'</div><button>'+t('حفظ الصلاحيات')+'</button>'))}
      ${confirmedForm(managerPath+'/action',csrf,t,actions('revoke',target+'<button class="secondary">'+t('إزالة المدير')+'</button>'),'هل تريد إزالة جميع صلاحيات هذا المدير؟')}
      </article>`;
  }).join('');
  return moderationFeedback(params,t)+grant+
    `<section class="cards moderation-editor">${list||'<div class="empty"><b>'+t('لا يوجد مديرون مضافون.')+'</b></div>'}</section>`+paging.pager;
}

export function createPanel({fetcher=(...x)=>fetch(...x),rows=candidates,matchOrigin}={}) {
  return async (req,env)=>{
    const url=new URL(req.url), path=url.pathname;
    const requested=url.searchParams.get('lang');
    const lang=['ar','en'].includes(requested)?requested:(findCookie(req,'__Host-cf-panel-lang')==='en'?'en':'ar');
    const t=translate(lang);
    const moderationEnabled=env.COREFETCH_MODERATION_ENABLED==='true';
    const switched=new URLSearchParams();
    const keys=path===commentPath?['view','q','page','saved','subject']:path===managerPath?['page','saved']:path===root+'/bans'?['page']:path===root?['q','state','page','saved']:[];
    for(const key of keys){
      for(const value of url.searchParams.getAll(key).slice(0,key==='page'?14:1)){
        if(value.length<=1024)switched.append(key,value);
      }
    }
    switched.set('lang',lang==='ar'?'en':'ar');
    const safePath=[root+'/bans',commentPath,managerPath].includes(path)?path:root;
    const render=(title,body,status=200,options={})=>html(title,body,status,{...options,lang,moderationEnabled,
      switchUrl:safePath+'?'+switched.toString(),
      localeCookie:req.method==='GET'&&requested===lang?cookie('__Host-cf-panel-lang',lang,31_536_000):''});
    const fail=(label,status=503)=>render(label,`<section class="callout"><p>${t('تعذّر تأكيد نتيجة الطلب.')}</p><a href="/panelads">${t('العودة إلى لوحة الإدارة')}</a></section>`,status);
    const expected=posts.has(path)?'POST':'GET';
    if(req.method!==expected)return new Response(null,{status:405,headers:{...security,Allow:expected}});
    if(path===api) {
      const pkg=url.searchParams.get('package');
      if(!pkg||pkg.length>200||!(/^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$/.test(pkg)))return response({error:'invalid_package'},400);
      try {
        if(!env.ADS_DB)return response({error:'ads_unavailable'},503);
        const items=await adItems(rows.filter(x=>x.package===pkg));
        const approvals=await adKeys(env.ADS_DB,items);
        return response({ads:items.filter(x=>approvals.get(x.key)==='approved').map(({position,image_url,target_url})=>({position,image_url,target_url}))});
      } catch {return response({error:'ads_unavailable'},503);}
    }
    const origin=matchOrigin||env.PANEL_ORIGIN||canonicalWorker;
    if(!allowedOrigin(origin,env))return new Response(null,{status:404,headers:security});
    // Only the public root moves between our two domains. OAuth callbacks,
    // sessions, assets and writes are handled on the active origin itself.
    if(allowedOrigin(url.origin,env)&&url.origin!==origin&&path===root&&req.method==='GET'){
      const destination=new URL(root,origin);
      if(requested==='ar'||requested==='en')destination.searchParams.set('lang',requested);
      return new Response(null,{status:302,headers:{...security,Location:destination.href,'Cache-Control':'no-store'}});
    }
    if(url.origin!==origin||url.protocol!=='https:')return new Response(null,{status:404,headers:security});
    if(panelAssets.has(path)){
      const [content,type]=panelAssets.get(path);
      return new Response(content,{headers:{...security,'Content-Type':type,'X-Content-Type-Options':'nosniff'}});
    }
    if(!env.PANEL_GITHUB_CLIENT_ID||!env.PANEL_GITHUB_CLIENT_SECRET||!/^[1-9]\d*$/.test(env.ADMIN_GITHUB_ID||'')||!env.ADS_DB)return fail('لوحة الإدارة غير مهيّأة');
    const requestOrigin=req.headers.get('Origin'), fetchSite=req.headers.get('Sec-Fetch-Site');
    const isolated=env.COREFETCH_ADMIN_ISOLATED==='true'&&origin===isolatedAdminOrigin(env);
    if(expected==='POST'&&(isolated
      ? ((fetchSite!==null&&fetchSite!=='same-origin')||
         (requestOrigin!==origin&&!(requestOrigin==='null'&&fetchSite==='same-origin')))
      : ((requestOrigin && requestOrigin!=='null' && requestOrigin!==origin)||fetchSite==='cross-site')))
      return fail('الطلب غير مسموح',403);
    const callback=origin+root+'/callback';
    // Namespace custom-domain sessions without invalidating legacy Worker sessions
    // if the project needs to restore its previous OAuth origin.
    const sessionHash=id=>hash(isolated||origin===customOrigin?origin+':'+id:id);
    try {
      if(path===root+'/login'){
        const state=random(),verifier=random();
        const to=new URL('https://github.com/login/oauth/authorize');
        to.search=new URLSearchParams({client_id:env.PANEL_GITHUB_CLIENT_ID,redirect_uri:callback,state,code_challenge:await hash(verifier),code_challenge_method:'S256'}).toString();
        const cookies=[cookie(flow,state+'.'+verifier+'.'+epoch(),600)];
        return origin===customOrigin?oauthHandoff(to.href,cookies,lang,{isLogin:true}):redirect(to.href,cookies);
      }
      if(path===root+'/callback'){
        const [state,verifier,time,extra]=findCookie(req,flow)?.split('.')||[];
        const code=url.searchParams.get('code');
        if(extra||!keyPattern.test(state||'')||!keyPattern.test(verifier||'')||!/^\d{10}$/.test(time||'')||
          epoch()-Number(time)>600||Number(time)>epoch()||state!==url.searchParams.get('state')||!(/^[A-Za-z0-9_-]{1,512}$/.test(code||'')))
          return fail('انتهت محاولة الدخول؛ حاول من جديد',400);
        const exchange=await bounded(fetcher,'https://github.com/login/oauth/access_token',{method:'POST',
          headers:{Accept:'application/json','Content-Type':'application/x-www-form-urlencoded'},
          body:new URLSearchParams({client_id:env.PANEL_GITHUB_CLIENT_ID,client_secret:env.PANEL_GITHUB_CLIENT_SECRET,code,redirect_uri:callback,code_verifier:verifier})});
        const {access_token}=await exchange.json();
        if(typeof access_token!=='string'||!(/^[!-~]{1,4096}$/.test(access_token)))return fail('تعذّر الدخول عبر GitHub',403);
        const user=await (await bounded(fetcher,'https://api.github.com/user',{
          headers:{Accept:'application/vnd.github+json',Authorization:'Bearer '+access_token,'User-Agent':'CoreFetch-Moderation'}
        })).json();
        if(user.type!=='User'||!Number.isSafeInteger(user.id)||user.id<1||!loginPattern.test(String(user.login||'')))
          return fail('هذا الحساب ليس حساب المشرف',403);
        const actor=await rolesFor(env,String(user.id));
        if(!actor.owner&&!actor.permissions.length)return fail('هذا الحساب ليس حساب المشرف',403);
        const id=random(), now=epoch();
        await env.ADS_DB.batch([
          env.ADS_DB.prepare('DELETE FROM panel_sessions WHERE expires_at <= ?').bind(now),
          env.ADS_DB.prepare('INSERT INTO panel_sessions(session_hash,github_id,expires_at) VALUES (?,?,?)').bind(await sessionHash(id),String(user.id),now+3600)
        ]);
        const destination=actor.owner?root:commentPath;
        const cookies=[cookie(flow,'',0),cookie(session,id,3600)];
        return origin===customOrigin?oauthHandoff(destination,cookies,lang):redirect(destination,cookies);
      }
      const id=findCookie(req,session), hashId=keyPattern.test(id||'')?await sessionHash(id):null;
      const active=hashId&&await env.ADS_DB.prepare('SELECT github_id FROM panel_sessions WHERE session_hash=? AND expires_at>?').bind(hashId,epoch()).first();
      const actor=active&&await rolesFor(env,String(active.github_id));
      if(!actor||(!actor.owner&&!actor.permissions.length)){
        // The public landing page has no session data; use a fixed origin for its sign-in and assets.
        const assetOrigin=origin===canonicalWorker?canonicalWorker:'';
        return expected==='GET'?render('لوحة إدارة CoreFetch',signIn(t,assetOrigin),200,{assetOrigin}):fail('يلزم تسجيل الدخول',401);
      }
      // HTML forms may send Origin: null under our no-referrer policy.
      // Always require a secret bound to the authenticated session for mutations.
      const csrf=await hash('CoreFetch panel form v1:'+id);
      const params=expected==='POST'?await form(req):null;
      if(expected==='POST'&&(!params||params.getAll('csrf').length!==1||params.get('csrf')!==csrf)){
        return fail('الطلب غير مسموح',403);
      }
      if(path===root+'/logout') {
        await env.ADS_DB.prepare('DELETE FROM panel_sessions WHERE session_hash=?').bind(hashId).run();
        const cookies=[cookie(session,'',0),cookie(flow,'',0)];
        return origin===customOrigin?oauthHandoff(root,cookies,lang,{isLogout:true}):redirect(root,cookies);
      }
      if(!moderationEnabled&&[commentPath,commentPath+'/action',managerPath,managerPath+'/action'].includes(path))
        return fail('لم يُعثر على العنصر المطلوب',404);
      if(path===commentPath){
        try {
          const view=url.searchParams.get('view')==='banned'?'banned':'comments';
          const data=await adminComments(env,actor,fetcher,firebaseSession,{view});
          return render('إدارة التعليقات',moderationCommentsPage(data,actor,url.searchParams,csrf,t),200,
            {section:'comments',csrf,owner:actor.owner});
        }catch{
          const retry=url.searchParams.get('view')==='banned'?commentPath+'?view=banned':commentPath;
          return render('تعذّرت العملية؛ حاول مرة أخرى',
            `<section class="callout"><p>${t('تعذّر تأكيد نتيجة الطلب.')}</p>
              <div class="card-links"><a href="${retry}">${t('إعادة المحاولة')}</a>
              <a href="${commentPath}">${t('التعليقات')}</a></div></section>`,503,{section:'comments',csrf,owner:actor.owner});
        }
      }
      if(path===commentPath+'/action'){
        const action=singleField(params,'action'), commentId=singleField(params,'commentId'),
          login=singleField(params,'login'), reason=singleField(params,'reason')||'', duration=singleField(params,'durationDays')||'';
        const input={action};
        if(['hide','restore','delete'].includes(action)){
          if(!idPattern.test(commentId||''))return fail('طلب الإدارة غير صالح',400);
          input.commentId=Number(commentId);
        } else if(['ban','unban'].includes(action)){
          if(!loginPattern.test(login||'')||reason.length>300||(duration&&(!/^[1-9]\d{0,2}$/.test(duration)||Number(duration)>365)))
            return fail('طلب الإدارة غير صالح',400);
          input.login=login;
          if(action==='ban'){
            input.reason=reason;
            if(duration)input.durationDays=Number(duration);
          }
        }else return fail('طلب الإدارة غير صالح',400);
        try {await runModeration(env,actor,input,fetcher,firebaseSession);}
        catch(err){return moderationError(err,fail);}
        const next=new URLSearchParams({saved:'1'});
        if(singleField(params,'view')==='banned')next.set('view','banned');
        if(singleField(params,'q'))next.set('q',singleField(params,'q').slice(0,100));
        next.set('page',pageNumber(singleField(params,'page')));
        return redirect(commentPath+'?'+next+(input.commentId&&action!=='delete'?'#comment-'+input.commentId:''));
      }
      if(!actor.owner)return path===root?redirect(commentPath):fail('الطلب غير مسموح',403);
      if(path===managerPath){
        try {
          const rows=await readManagers(env,actor);
          return render('إدارة المديرين',managersPage(rows,url.searchParams,csrf,t),200,{section:'managers',csrf});
        }catch(err){return moderationError(err,fail);}
      }
      if(path===managerPath+'/action'){
        const action=singleField(params,'action');
        const permissions=params.getAll('permission');
        if(!['grant','update','revoke'].includes(action)||permissions.length>availablePermissions.length||
          new Set(permissions).size!==permissions.length||permissions.some(p=>!availablePermissions.includes(p))||
          (action==='revoke'?permissions.length!==0:permissions.length===0))return fail('طلب الإدارة غير صالح',400);
        try {
          let target;
          if(action==='grant'){
            const login=singleField(params,'login');
            if(!loginPattern.test(login||''))return fail('طلب الإدارة غير صالح',400);
            target=await fetchRoleTarget(env,fetcher,login);
          } else {
            const githubId=singleField(params,'githubId');
            if(!idPattern.test(githubId||''))return fail('طلب الإدارة غير صالح',400);
            target=(await readManagers(env,actor)).find(row=>String(row.githubId)===githubId);
            if(!target)return fail('لم يُعثر على العنصر المطلوب',404);
          }
          await setManager(env,actor,target,permissions);
        }catch(err){return moderationError(err,fail);}
        return redirect(managerPath+'?saved=1&page='+pageNumber(singleField(params,'page')));
      }
      if(path===root+'/bans'){
        try {return await bansPage(env,fetcher,url.searchParams,csrf,render,t);}
        catch(error){
          if(!(error instanceof FirebasePanelError))throw error;
          return render('تعذّر تحميل التطبيقات المحظورة',
            `<div class="callout"><p>${t('رمز التشخيص:')} <code dir="ltr">${escape(error.message)}</code></p><a href="/panelads/bans">${t('إعادة المحاولة')}</a></div>`,
            503,{section:'bans',csrf});
        }
      }
      if(path===root+'/unban'){
        const doc=params?.get('id'), date=params?.get('version');
        if(!docId.test(doc||'')||doc==='.'||doc==='..'||!timeStamp.test(date||''))return fail('طلب رفع الحظر غير صالح',400);
        const {collection,headers}=await firebaseSession(env,fetcher);
        const dest=new URL(collection+'/'+encodeURIComponent(doc));
        dest.searchParams.set('currentDocument.updateTime',date);
        await bounded(fetcher,dest,{method:'DELETE',headers});
        return redirect(root+'/bans');
      }
      const items=await adItems(rows);
      if(path===root+'/decision'){
        const key=params?.get('key'), decision=params?.get('decision');
        if(!['approved','rejected'].includes(decision)||!items.some(x=>x.key===key))return fail('الإعلان غير موجود في الفهرس الحالي',400);
        await env.ADS_DB.prepare('INSERT INTO ad_decisions(ad_key,decision,reviewed_at) VALUES (?,?,?) ON CONFLICT(ad_key) DO UPDATE SET decision=excluded.decision,reviewed_at=excluded.reviewed_at')
          .bind(key,decision,epoch()).run();
        return redirect(root+'?saved='+key+'#ad-'+key);
      }
      const decisions=await adKeys(env.ADS_DB,items);
      const changed=url.searchParams.get('saved');
      const labels={all:t('الكل'),pending:t('قيد المراجعة'),approved:t('منشور'),rejected:t('موقوف')};
      const counts={all:items.length,pending:0,approved:0,rejected:0};
      for(const ad of items)counts[decisions.get(ad.key)||'pending']++;
      const filter=url.searchParams.get('state');
      const activeFilter=['pending','approved','rejected'].includes(filter)?filter:'all';
      const q=(url.searchParams.get('q')||'').trim().slice(0,100);
      const norm=value=>String(value).normalize('NFKC').toLowerCase();
      const listUrl=(state=activeFilter,page=1)=>{
        const args=new URLSearchParams();
        if(state!=='all')args.set('state',state);
        if(q)args.set('q',q);
        if(page>1)args.set('page',String(page));
        return root+(args.size?'?'+args.toString():'');
      };
      const filters=Object.entries(labels).map(([state,label])=>
        `<a class="filter" href="${escape(listUrl(state))}"${state===activeFilter?' aria-current="page"':''}>${label}<bdi>${counts[state]}</bdi></a>`).join('');
      const search=`<form class="search" action="/panelads" method="get">${activeFilter==='all'?'':input('state',activeFilter)}
        <input type="search" name="q" aria-label="${t('بحث بالاسم أو باسم الحزمة')}" placeholder="${t('بحث بالاسم أو باسم الحزمة')}" maxlength="100" value="${escape(q)}">
        <button class="quiet">${t('بحث')}</button></form>`;
      const matches=items.filter(ad=>(activeFilter==='all'||activeFilter===(decisions.get(ad.key)||'pending'))&&
        (!q||norm(ad.name).includes(norm(q))||norm(ad.package).includes(norm(q))))
        .sort((a,b)=>Number(decisions.has(a.key))-Number(decisions.has(b.key)));
      const pageSize=20;
      const topPage=Math.max(1,Math.ceil(matches.length/pageSize));
      const savedIndex=changed?matches.findIndex(ad=>ad.key===changed):-1;
      const requestedPage=Number(url.searchParams.get('page'));
      const page=savedIndex>=0?Math.floor(savedIndex/pageSize)+1:
        Math.min(topPage,Math.max(1,Number.isSafeInteger(requestedPage)?requestedPage:1));
      const first=(page-1)*pageSize;
      const pager=topPage>1?`<nav class="pager" aria-label="${t('ترقيم الصفحات')}">
        ${page>1?`<a class="button quiet" href="${escape(listUrl(activeFilter,page-1))}">${t('السابق')}</a>`:''}
        <p class="meta">${t('الصفحة')} <bdi>${page} / ${topPage}</bdi></p>
        ${page<topPage?`<a class="button quiet" href="${escape(listUrl(activeFilter,page+1))}">${t('التالي')}</a>`:''}</nav>`:'';
      const cards=matches.slice(first,first+pageSize).map(ad=>{
        const state=decisions.get(ad.key)||'pending';
        const notice=changed===ad.key&&state!=='pending'
          ? `<p role="status" class="saved">${state==='approved'?t('تم قبول الإعلان. يُعرض الآن في التطبيق.'):t('تم حفظ القرار. لن يُعرض هذا الإعلان في التطبيق.')}</p>`
          : '';
        return `<article id="ad-${ad.key}">
          <header class="card-title"><div class="identity"><h2>${escape(ad.name)}</h2>
          <small><bdi dir="ltr">${escape(ad.package)}</bdi></small></div><span class="badge ${state}">${labels[state]}</span></header>
          <p class="meta"><b>${t('الموضع:')}</b> ${ad.position==='top'?t('أعلى تفاصيل التطبيق'):t('أسفل تفاصيل التطبيق')}</p>
          ${notice}
          <div class="card-links"><a href="${escape(ad.image_url)}" target="_blank" rel="noopener noreferrer">${t('معاينة الصورة ↗')}</a>
          <a href="${escape(ad.target_url)}" target="_blank" rel="noopener noreferrer">${t('فتح الوجهة ↗')}</a></div>
          <form class="actions" action="/panelads/decision" method="post" data-review-form data-progress="${escape(t('جارٍ حفظ القرار…'))}">
            ${input('csrf',csrf)}${input('key',ad.key)}
            <button name="decision" value="approved"${state==='approved'?' disabled':''}>${state==='approved'?t('تم القبول'):t('قبول الإعلان')}</button>
            <button class="secondary" name="decision" value="rejected"${state==='rejected'?' disabled':''}>${state==='approved'?t('إيقاف النشر'):state==='rejected'?t('تم الإيقاف'):t('رفض الإعلان')}</button>
            <small class="save-status" role="status" data-save-status></small>
          </form>
        </article>`;
      }).join('');
      const range=matches.length?`<p class="list-heading">${t('عرض')} <bdi>${first+1}–${Math.min(first+pageSize,matches.length)}</bdi> ${t('من')} <bdi>${matches.length}</bdi></p>`:'';
      return render('مراجعة الإعلانات',`<div class="filters" aria-label="${t('تصفية الإعلانات')}">${filters}</div>`+search+range+
        `<section class="cards" aria-label="${t('قائمة الإعلانات')}">`+
        (cards||`<div class="empty"><b>${t('لا توجد إعلانات في هذه الحالة.')}</b><p>${t('جرّب اختيار حالة أخرى لعرض بقية المقترحات.')}</p></div>`)+
        '</section>'+pager,200,{section:'ads',csrf,subtitle:'راجع مقترحات المطورين قبل النشر. تغيير الصورة أو الوجهة يعيد الإعلان إلى المراجعة.'});
    } catch {return fail('الخدمة غير متاحة الآن؛ تحقق من الإعدادات');}
  };
}
export const handlePanel=createPanel();
