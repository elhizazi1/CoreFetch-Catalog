import {isolatedAdminOrigin} from './corefetch-panel.mjs';
// Public web only. Activation is independently gated on completed admin and consent migration.
export const publicCatalogOrigin='https://corefetch.siwane.xyz';
const slots=new Map([['/','5428029294'],['/index.html','5428029294'],['/details','2007659033'],['/details.html','2007659033']]);
export const webAdsEnabled=env=>env.COREFETCH_ADMIN_ISOLATED==='true'&&!!isolatedAdminOrigin(env)&&env.COREFETCH_WEB_ADS_ENABLED==='true'&&env.COREFETCH_ADS_CONSENT_READY==='true';
export async function catalogHtml(request,env){
  const url=new URL(request.url);
  const response=await env.ASSETS.fetch(request);
  if(request.method!=='GET'||url.origin!==publicCatalogOrigin||!slots.has(url.pathname)||!webAdsEnabled(env)||!response.ok||!/^text\/html(?:;|$)/i.test(response.headers.get('Content-Type')||''))return response;
  // Transform only the trusted published template. Unknown or mismatched markup
  // remains inactive; do not weaken policy on an unrelated static document.
  const html=await response.clone().text(),slot=slots.get(url.pathname);
  const placement=slot==='5428029294'?'catalog-home':'catalog-detail';
  const marker='data-ad-placement="'+placement+'"';
  const policy=/<meta http-equiv="Content-Security-Policy" content="[^"]*">/i;
  const bootstrap='<script src="/bootstrap.js"></script>',store='<script src="/store.js" defer></script>';
  if(!html.includes(marker)||!policy.test(html)||!html.includes(bootstrap)||!html.includes(store))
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
  const transformed=html.replace(policy,'').replace('<meta name="referrer" content="no-referrer">','<meta name="referrer" content="strict-origin-when-cross-origin">')
    .replace(bootstrap,'<script nonce="'+nonce+'" src="/bootstrap.js"></script>')
    .replace(store,'<script nonce="'+nonce+'" src="/store.js" defer></script>\n<script nonce="'+nonce+'" src="/catalog-ads.js" defer></script>')
    .replace(marker,marker+' data-manual-ad-ready="true" data-ad-slot="'+slot+'"');
  return new Response(transformed,{status:response.status,headers});
}
