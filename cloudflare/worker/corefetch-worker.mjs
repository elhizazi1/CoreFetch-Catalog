import {handlePanel,isPanelRoute,firebaseSession,isolatedAdminOrigin,createPanel} from './corefetch-panel.mjs';
import {isModerationRoute,makeModerationApi} from './corefetch-moderation.mjs';
import {handleAuth,isAuthRoute} from './corefetch-auth.mjs';
import {handlePublicReviews,syncPublicReviews} from './corefetch-reviews.mjs';
import {runReleaseBatch} from './corefetch-release-batch.mjs';
import {discoveryTick,localSlot} from './corefetch-discovery-queue.mjs';
import {catalogHtml,webAdsEnabled,publicCatalogOrigin} from './corefetch-web-ads.mjs';

const handleModeration=makeModerationApi(firebaseSession);


const privacyHtml = "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<title>Privacy · CoreFetch</title>\n<meta name=\"description\" content=\"How the CoreFetch web catalog handles browsing data, preferences, external links and privacy requests.\">\n<link rel=\"canonical\" href=\"https://corefetch.siwane.xyz/privacy\">\n<link rel=\"stylesheet\" href=\"/privacy.css?v=2\">\n</head>\n<body class=\"cf-privacy\">\n<main class=\"cf-policy-wrap\" aria-label=\"CoreFetch privacy\">\n  <article class=\"cf-policy\" id=\"english\" lang=\"en\">\n    <header class=\"cf-policy-top\">\n      <a href=\"/\" class=\"cf-policy-back\"><span aria-hidden=\"true\">‹</span> Back to catalog</a>\n      <nav class=\"cf-policy-lang\" aria-label=\"Languages\"><a href=\"#english\" lang=\"en\" aria-current=\"true\">English</a><a href=\"#arabic\" lang=\"ar\">العربية</a></nav>\n    </header>\n    <div class=\"cf-policy-hero\"><div class=\"cf-policy-brand\">CoreFetch <span aria-hidden=\"true\">·</span> Web catalog</div>\n      <h1>Privacy</h1>\n      <p>How the public web catalog handles your data. This notice does not cover the Android app or the separate administration services.</p>\n      <p class=\"cf-policy-date\">Updated <time datetime=\"2026-12-08\">8 December 2026</time></p>\n    </div>\n    <div class=\"cf-policy-grid\">\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">01</span><h2>Browsing and preferences</h2><p>No sign-in is required to browse. Your browser stores your language, theme and layout locally. Session storage restores your position when you reload an app detail page. You can clear these values in your browser’s site data settings.</p></section>\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">02</span><h2>Hosting and request logs</h2><p>Cloudflare serves and protects the site. It processes technical request data such as the requested page and IP address. Production Worker logging is enabled; Cloudflare may retain invocation and diagnostic logs in its dashboard for troubleshooting.</p></section>\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">03</span><h2>External sources and support</h2><p>Images and release links may use external providers, such as GitHub. The optional support buttons link to external services; CoreFetch does not process payments. Those services’ privacy notices apply when your browser connects to them.</p></section>\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">04</span><h2>Advertising</h2><p>The web catalog does not serve ads, including Google AdSense.</p></section>\n    </div>\n    <footer class=\"cf-policy-contact\"><div><h2>Privacy questions?</h2><p>Send us an email. Please don’t post personal data in public issues.</p></div><a href=\"mailto:info@siwane.xyz\"><bdi>info@siwane.xyz</bdi></a></footer>\n  </article>\n  <article class=\"cf-policy\" id=\"arabic\" lang=\"ar\" dir=\"rtl\">\n    <header class=\"cf-policy-top\">\n      <a href=\"/\" class=\"cf-policy-back\"><span aria-hidden=\"true\">›</span> العودة إلى الفهرس</a>\n      <nav class=\"cf-policy-lang\" aria-label=\"اللغة\"><a href=\"#english\" lang=\"en\">English</a><a href=\"#arabic\" lang=\"ar\" aria-current=\"true\">العربية</a></nav>\n    </header>\n    <div class=\"cf-policy-hero\"><div class=\"cf-policy-brand\"><bdi>CoreFetch</bdi> <span aria-hidden=\"true\">·</span> فهرس الويب</div>\n      <h1>الخصوصية</h1>\n      <p>كيف يتعامل فهرس الويب العام مع بياناتك. لا يشمل هذا الإشعار تطبيق أندرويد أو خدمات الإدارة المنفصلة.</p>\n      <p class=\"cf-policy-date\">آخر تحديث: <time datetime=\"2026-12-08\">٨ ديسمبر ٢٠٢٦</time></p>\n    </div>\n    <div class=\"cf-policy-grid\">\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">٠١</span><h2>التصفح والتفضيلات</h2><p>لا يتطلب تصفح الفهرس تسجيل الدخول. يحفظ متصفحك اللغة والمظهر وطريقة العرض محليًا. ويستعيد تخزين الجلسة موضعك عند إعادة تحميل صفحة التفاصيل. يمكنك مسح هذه البيانات من إعدادات بيانات الموقع في متصفحك.</p></section>\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">٠٢</span><h2>الاستضافة وسجلات الطلبات</h2><p>تستضيف Cloudflare الموقع وتحميه، وتعالج بيانات تقنية مثل الصفحة المطلوبة وعنوان IP. تسجيل أحداث خدمة Worker مفعّل في بيئة الإنتاج، وقد تحتفظ Cloudflare بسجلات الاستدعاء والتشخيص في لوحة التحكم لمعالجة الأعطال.</p></section>\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">٠٣</span><h2>المصادر الخارجية والدعم</h2><p>قد تأتي الصور وروابط الإصدارات من جهات خارجية مثل GitHub. تنقلك أزرار الدعم الاختياري إلى خدمات خارجية؛ لا يعالج CoreFetch المدفوعات. وتنطبق إشعارات الخصوصية الخاصة بتلك الخدمات عند اتصال متصفحك بها.</p></section>\n      <section><span class=\"cf-policy-num\" aria-hidden=\"true\">٠٤</span><h2>الإعلانات</h2><p>لا يعرض فهرس الويب أي إعلانات، بما فيها إعلانات Google AdSense.</p></section>\n    </div>\n    <footer class=\"cf-policy-contact\"><div><h2>لديك سؤال عن الخصوصية؟</h2><p>راسلنا بالبريد الإلكتروني، ولا تنشر بيانات شخصية في البلاغات العامة.</p></div><a href=\"mailto:info@siwane.xyz\"><bdi>info@siwane.xyz</bdi></a></footer>\n  </article>\n</main>\n</body>\n</html>\n";
const privacyCss = "/* Support cards used by the catalog only. No external fonts, scripts or embeds. */\n.cf-support{margin-block:clamp(2rem,6vw,4.5rem) 1rem;padding:clamp(.95rem,3vw,1.7rem);background:linear-gradient(135deg,color-mix(in srgb,var(--brand,#14b8a6) 8%,var(--surface,#fff)),var(--surface,#fff) 72%);border:1px solid var(--line,#dce5e7);border-radius:24px;color:var(--text,#172425);scroll-margin-block-start:6rem}\n.cf-support-head{display:flex;align-items:center;gap:.85rem;margin-block-end:1.05rem}\n.cf-support-mark,.cf-support-icon{display:grid;place-items:center;flex:none;border-radius:12px;width:2.55rem;height:2.55rem}\n.cf-support-mark{background:color-mix(in srgb,var(--accent,#14b8a6) 16%,transparent);color:var(--accent,#087c70)}\n.cf-support svg{width:1.15rem;height:1.15rem;display:block}\n.cf-support h2{font:inherit;font-size:clamp(1.2rem,3vw,1.55rem);font-weight:750;margin:0}\n.cf-support p{margin:.18rem 0 0;color:var(--muted,#526264);line-height:1.5}\n.cf-support-links{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));list-style:none;padding:0;margin:0;gap:.6rem}\n.cf-support-link{--tint:#d94b88;display:flex;align-items:center;gap:.5rem;min-block-size:3.45rem;height:100%;padding:.48rem .64rem;border:1px solid var(--line,#dce5e7);border-radius:14px;background:var(--surface,#fff);color:var(--text,#172425);text-decoration:none;font-weight:650;font-size:.9rem;line-height:1.3}\n.cf-support-link:hover{background:color-mix(in srgb,var(--tint) 7%,var(--surface,#fff));border-color:color-mix(in srgb,var(--tint) 47%,var(--line,#dce5e7))}\n.cf-support-link:focus-visible,.cf-privacy a:focus-visible{outline:2px solid var(--accent,#087c70);outline-offset:3px}\n.cf-support-icon{width:2rem;height:2rem;border-radius:9px;background:color-mix(in srgb,var(--tint) 17%,transparent);color:color-mix(in srgb,var(--tint) 64%,var(--text,#172425))}\n.cf-support-kofi{--tint:#e66c55}.cf-support-coffee{--tint:#c88715}.cf-support-paypal{--tint:#457bd5}\n.cf-support svg.cf-out{width:.9rem;height:.9rem;margin-inline-start:auto;color:var(--muted,#526264);flex:none}\n.cf-copy-ar,.cf-copy-zh{display:none}html:lang(ar) .cf-copy-en,html:lang(zh) .cf-copy-en{display:none}html:lang(ar) .cf-copy-ar,html:lang(zh) .cf-copy-zh{display:inline}\n@media(max-width:53rem){.cf-support-links{grid-template-columns:repeat(2,minmax(0,1fr))}}\n@media(max-width:23rem){.cf-support-link{font-size:.84rem;padding:.42rem;gap:.36rem}.cf-support svg.cf-out{display:none}.cf-support-icon{width:1.68rem;height:1.68rem}}\n\n/* Privacy page: styles stay scoped so the catalog layout and theme are unchanged. */\n.cf-privacy{color-scheme:light dark;--bg:#f1f6f7;--paper:#fff;--raised:#e8f3f3;--line:#d4e3e5;--text:#15272f;--muted:#425a61;--accent:#087669;margin:0;background:var(--bg);color:var(--text);font:1rem/1.7 system-ui,sans-serif}\n@media(prefers-color-scheme:dark){.cf-privacy{--bg:#101218;--paper:#181b24;--raised:#20292e;--line:#303a45;--text:#f3f6fb;--muted:#bdc9d4;--accent:#85e3d2}}\n.cf-privacy *, .cf-privacy *::before,.cf-privacy *::after{box-sizing:border-box}\n.cf-policy-wrap{width:min(90%,66rem);margin:auto;padding-block:1.2rem clamp(2.5rem,8vw,5rem)}\n.cf-policy#arabic:not(:target),.cf-policy-wrap:has(#arabic:target) #english{display:none}\n.cf-policy-top{display:flex;align-items:center;justify-content:space-between;padding-block:.3rem 1.15rem;gap:.7rem;flex-wrap:wrap}\n.cf-privacy a{color:var(--accent);text-underline-offset:.19em}\n.cf-policy-back,.cf-policy-lang a{font-size:.9rem;font-weight:650;text-decoration:none}\n.cf-policy-back{display:inline-flex;align-items:center;gap:.45rem}.cf-policy-back span{font-size:1.35em;line-height:1}\n.cf-policy-lang{display:flex;gap:.18rem;border:1px solid var(--line);border-radius:999px;padding:.2rem;background:var(--paper)}\n.cf-policy-lang a{padding:.3rem .72rem;min-block-size:2.4rem;display:grid;place-items:center;border-radius:999px}\n.cf-policy-lang a[aria-current]{color:var(--text);background:var(--raised)}\n.cf-policy-hero{background:radial-gradient(ellipse at 80% 10%,var(--raised),transparent 76%),var(--paper);border:1px solid var(--line);border-radius:26px;padding:clamp(1.25rem,5vw,3rem)}\n.cf-policy-brand,.cf-policy-date{color:var(--accent);font-size:.88rem;font-weight:700}\n.cf-policy h1{font-size:clamp(2.2rem,7vw,4rem);line-height:1.12;margin:.35em 0 .24em;letter-spacing:-.04em}\n.cf-policy[dir=rtl] h1{letter-spacing:normal}\n.cf-policy p{margin:0;color:var(--muted)}.cf-policy-hero>p{max-width:62ch}\n.cf-policy-hero .cf-policy-date{margin-block-start:1.15rem;color:var(--accent)}\n.cf-policy-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem;margin-block:1rem}\n.cf-policy-grid section,.cf-policy-contact{border:1px solid var(--line);border-radius:18px;background:var(--paper);padding:clamp(1rem,3vw,1.55rem);overflow-wrap:anywhere}\n.cf-policy h2{font-size:1.14rem;line-height:1.4;margin:.45rem 0 .32rem}\n.cf-policy-num{display:inline-block;min-width:2.05rem;text-align:center;line-height:1.9;border-radius:8px;background:var(--raised);color:var(--accent);font-size:.86rem;font-weight:750}\n.cf-policy .cf-policy-contact{display:flex;align-items:center;justify-content:space-between;gap:1rem;background:var(--raised);flex-wrap:wrap}\n.cf-policy-contact h2{margin-top:0}.cf-policy-contact a{padding:.62rem .9rem;background:var(--paper);border:1px solid var(--line);border-radius:11px;font-weight:700;text-decoration:none}\n@media(max-width:43rem){.cf-policy-grid{grid-template-columns:1fr}.cf-policy-top{gap:.45rem}}\n";

export default {
  // Cloudflare serves matching static files first. No public URL can dispatch a job.
  fetch(request, env) {
    const url=new URL(request.url),path=url.pathname;
    if(env.COREFETCH_ADMIN_ISOLATED==='true'){
      // Public catalog Worker must never serve privileged web admin routes.
      // The public app ad endpoint is a separate, approved-metadata API.
      const forbidden=()=>new Response(null,{status:404,headers:{'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
      if(path==='/panelads'||path.startsWith('/panelads/')){
        const adminOrigin=isolatedAdminOrigin(env);
        if(!adminOrigin)return forbidden();
        if(url.origin===adminOrigin)
          return isPanelRoute(path)?createPanel({matchOrigin:adminOrigin})(request,env):forbidden();
        if(path==='/panelads'&&request.method==='GET'){
          const dest=new URL('/panelads',adminOrigin);
          const lang=url.searchParams.get('lang');if(['ar','en'].includes(lang))dest.searchParams.set('lang',lang);
          const headers=new Headers({'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"});
          for(const name of ['__Host-cf-ads-session','__Host-cf-ads-flow','__Host-cf-panel-lang'])
            headers.append('Set-Cookie',name+'=; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=0');
          // Use a browser navigation rather than a 3xx: legacy vanity proxies
          // may follow server redirects and expose the admin page at their origin.
          return new Response('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url='+dest.href+'"><title>CoreFetch administration</title><a href="'+dest.href+'">Continue to administration</a>',{headers});
        }
        return forbidden();
      }
      // Retain the native Android moderation contract, which explicitly uses
      // bearer authentication. Reject browser calls to its privileged routes.
      if(isModerationRoute(path)&&path!=='/api/moderation/hidden'&&
         (request.headers.has('Origin')||request.headers.has('Sec-Fetch-Site')))
        return new Response(null,{status:403,headers:{'Cache-Control':'no-store'}});
    }
    if ((request.method === 'GET' || request.method === 'HEAD') &&
        (path === '/privacy' || path === '/privacy.html' || path === '/privacy.css')) {
      const css = path === '/privacy.css';
      const policy=webAdsEnabled(env)&&url.origin===publicCatalogOrigin
        ?privacyHtml.replace('The web catalog does not serve ads, including Google AdSense.',
          'The public catalog may show manually placed Google AdSense advertising. Google and its advertising partners may use identifiers, cookies, IP addresses and browser information to select, deliver and measure ads according to your applicable consent choices. Manage choices through the Google privacy message where available. See <a href="https://policies.google.com/technologies/partner-sites">how Google uses information from sites</a>.')
         .replace('لا يعرض فهرس الويب أي إعلانات، بما فيها إعلانات Google AdSense.',
          'قد يعرض الفهرس العام إعلانات Google AdSense في مواضع محددة. قد تستخدم Google وشركاؤها معرّفات وملفات تعريف ارتباط وعناوين IP ومعلومات المتصفح لاختيار الإعلانات وعرضها وقياسها وفقًا لاختيارات الموافقة المعمول بها. يمكنك إدارة خياراتك من رسالة خصوصية Google حيثما تتوفر. اقرأ <a href="https://policies.google.com/technologies/partner-sites">كيفية استخدام Google للمعلومات من المواقع</a>.')
        :privacyHtml;
      return new Response(request.method === 'HEAD' ? null : css ? privacyCss : policy, {headers: {
        'Content-Type': css ? 'text/css; charset=utf-8' : 'text/html; charset=utf-8',
        'Cache-Control': css?'public, max-age=300':'no-store',
        'Content-Security-Policy': "default-src 'none'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        'X-Content-Type-Options': 'nosniff',
      }});
    }
    if (path==='/.well-known/assetlinks.json' && (request.method==='GET' || request.method==='HEAD')) {
      const fingerprint=String(env.COREFETCH_APP_LINK_SHA256||'').trim().toUpperCase();
      const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'};
      const valid=/^(?:[0-9A-F]{2}:){31}[0-9A-F]{2}$/.test(fingerprint);
      if(!valid)return new Response(null,{status:404,headers});
      const association=[{
        relation:['delegate_permission/common.handle_all_urls'],
        target:{namespace:'android_app',package_name:'xyz.siwane.shizucorefetch',sha256_cert_fingerprints:[fingerprint]}
      }];
      return new Response(request.method==='HEAD'?null:JSON.stringify(association),{headers});
    }
    if (isModerationRoute(path)) return handleModeration(request,env);
    if (path==='/api/reviews') return handlePublicReviews(request,env);
    if (isAuthRoute(path)) return handleAuth(request, env);
    if (isPanelRoute(path)) return handlePanel(request, env);
    if (request.method==='GET' || request.method==='HEAD') {
      if(path==='/app/details'||path==='/app/open'){
        const destination=new URL(request.url);
        destination.pathname='/details';
        if(path==='/app/open')destination.searchParams.set('open','unavailable');
        return Response.redirect(destination.href,302);
      }
    }
    if((request.method==='GET'||request.method==='HEAD')&&['/','/index.html','/details','/details.html'].includes(path))return catalogHtml(request,env);
    return env.ASSETS.fetch(request);
  },
  async scheduled(event, env, ctx) {
    if(event.cron === '* * * * *'){
      const discovery=await discoveryTick(event,env).catch(()=>({status:'discovery_unavailable'}));
      if(discovery.status==='discovery_unavailable')console.warn('CoreFetch discovery failed; leaving candidates queued');
      // During a discovery window, releases still get measured and queued.
      const discoveryWindow=env.COREFETCH_DISCOVERY_MODE==='live'&&Boolean(localSlot(event.scheduledTime));
      const quarterHour=Number.isFinite(event.scheduledTime)&&Math.floor(event.scheduledTime/60000)%15===0;
      await runReleaseBatch({cron:event.cron,scheduledTime:event.scheduledTime,deferDispatch:discoveryWindow||!quarterHour},env);
      return;
    }
    if(event.cron==='27 */2 * * *'&&env.ADS_DB){
      // Independent of catalog publishing: maintain review snapshots without a GitHub runner.
      const sync=syncPublicReviews(env).catch(()=>console.warn('CoreFetch review refresh failed; keeping previous snapshot'));
      if(ctx)ctx.waitUntil(sync);else await sync;
    }
  }
};
