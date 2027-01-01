import {isolatedAdminOrigin} from './corefetch-panel.mjs';
// Public web only. Shared-origin deployment must be explicitly approved; consent readiness is always required.
export const publicCatalogOrigin='https://corefetch.siwane.xyz';
const homeSlots=[['catalog-home','5428029294'],['catalog-home-secondary','7720606988']];
const detailSlots=[['catalog-detail','2007659033'],['catalog-detail-secondary','3046864807']];
const slots=new Map([['/',homeSlots],['/index.html',homeSlots],['/details',detailSlots],['/details.html',detailSlots]]);
const separateOrigin=env=>env.COREFETCH_ADMIN_ISOLATED==='true'&&!!isolatedAdminOrigin(env);
export const webAdsEnabled=env=>(separateOrigin(env)||env.COREFETCH_ADS_SHARED_ORIGIN_APPROVED==='true')&&env.COREFETCH_WEB_ADS_ENABLED==='true'&&env.COREFETCH_ADS_CONSENT_READY==='true';
// Do not load third-party ads into an authenticated panel browser's public pages.
// This is defense in depth, not cross-origin isolation: administrators should
// keep browsing and management in separate browser profiles.
const panelSession=request=>/(?:^|;\s*)__Host-cf-ads-(?:session|flow)=/.test(request.headers.get('Cookie')||'');
export async function catalogHtml(request,env){
  const url=new URL(request.url);
  const response=await env.ASSETS.fetch(request);
  if(request.method!=='GET'||url.origin!==publicCatalogOrigin||!slots.has(url.pathname)||!webAdsEnabled(env)||panelSession(request)||!response.ok||!/^text\/html(?:;|$)/i.test(response.headers.get('Content-Type')||''))return response;
  // Transform only the trusted published template. Unknown or mismatched markup
  // remains inactive; do not weaken policy on an unrelated static document.
  const html=await response.clone().text(),pageSlots=slots.get(url.pathname);
  const markers=pageSlots.map(([placement,slot])=>['data-ad-placement="'+placement+'"',slot]);
  const policy=/<meta http-equiv="Content-Security-Policy" content="[^"]*">/i;
  const bootstrap='<script src="/bootstrap.js"></script>',store='<script src="/store.js" defer></script>';
  if(!markers.every(([marker])=>html.includes(marker))||!policy.test(html)||!html.includes(bootstrap)||!html.includes(store))
    return response;
  const nonce=btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(24))));
  const headers=new Headers(response.headers);
  headers.delete('Content-Length');headers.delete('ETag');headers.delete('Content-Encoding');
  headers.set('Cache-Control','private, no-store');
  headers.set('Referrer-Policy','strict-origin-when-cross-origin');
  headers.set('Content-Security-Policy',[
    "default-src 'none'","object-src 'none'","base-uri 'none'","form-action 'none'","frame-ancestors 'none'",
    "script-src 'nonce-"+nonce+"' 'strict-dynamic' 'unsafe-eval' https:",
    "style-src 'self' 'unsafe-inline' https:","img-src 'self' https: data:","connect-src 'self' https:",
    "frame-src https:","font-src 'self' https: data:","media-src https:","worker-src 'none'"
  ].join('; '));
  let transformed=html.replace(policy,'').replace('<meta name="referrer" content="no-referrer">','<meta name="referrer" content="strict-origin-when-cross-origin">')
    .replace(bootstrap,'<script nonce="'+nonce+'" src="/bootstrap.js"></script>')
    .replace(store,'<script nonce="'+nonce+'" src="/store.js" defer></script>\n<script nonce="'+nonce+'" src="/catalog-ads.js" defer></script>')
    ;
  for(const [marker,slot] of markers)transformed=transformed.replace(marker,marker+' data-manual-ad-ready="true" data-ad-slot="'+slot+'"');
  return new Response(transformed,{status:response.status,headers});
}
