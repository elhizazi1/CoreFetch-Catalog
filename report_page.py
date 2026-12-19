import html
import json
import re
from urllib.parse import urlparse

ROLE_AR = {'mandatory': 'إلزامي', 'optional': 'اختياري', 'secondary': 'ثانوي'}
KIND_AR = {'open_source': 'مفتوح المصدر', 'source_available': 'سورس متاح',
           'source_unverified': 'سورس غير مؤكد', 'no_source_found': 'بلا سورس علني'}

PAGE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>تقرير فهرس Shizuku</title>
<style>
:root{--bg:#0c1424;--card:#16233a;--line:#26385a;--text:#e6eefb;--mute:#9db0cb;--acc:#7cf0c8;--warn:#ffd479;--mand:#7cf0c8;--opt:#7cb8ff;--sec:#d3a6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:20px 14px 40px}
a{color:var(--acc)}h1{font-size:1.5rem;margin:0 0 6px}h2{font-size:1.1rem;margin:30px 0 12px}
.status{display:flex;flex-wrap:wrap;gap:8px;align-items:center;color:var(--mute);font-size:.9rem}
.pill{padding:2px 10px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--text)}
.pill.ok{border-color:#2e7d62;color:var(--acc)}.pill.wait{border-color:#8a6a1f;color:var(--warn)}
.hero{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin:18px 0 16px}
.hero .tile strong{font-size:2rem}
.tile{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;min-width:0}
.tile strong{display:block;font-size:1.5rem;color:var(--acc);line-height:1.2}.tile span{color:var(--mute);font-size:.9rem}
.tiles{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin:0 0 6px}
.bar{display:flex;height:12px;border-radius:999px;overflow:hidden;background:var(--line);margin:12px 0 14px}
.bar i{display:block;height:100%}.legend{display:flex;flex-wrap:wrap;gap:8px 18px;color:var(--mute);font-size:.9rem}
.legend b{color:var(--text)}.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-inline-end:6px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 16px 18px;min-width:0}
.split{display:grid;grid-template-columns:1fr;gap:12px;margin:0 0 8px}
.tools{position:sticky;top:0;z-index:2;background:var(--bg);padding:12px 0;display:grid;grid-template-columns:1fr;gap:10px}
input,select{width:100%;min-height:42px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--text);padding:0 12px;font:inherit}
#visible{color:var(--mute);margin:4px 0}
table{width:100%;border-collapse:collapse}th{text-align:start;color:var(--mute);font-weight:600;font-size:.85rem;border-bottom:1px solid var(--line);padding:8px}
td{padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}td small{display:block;color:var(--mute)}
.badge{display:inline-block;padding:1px 10px;border-radius:999px;border:1px solid currentColor;font-size:.85rem}
.r-mandatory{color:var(--mand)}.r-optional{color:var(--opt)}.r-secondary{color:var(--sec)}
nav.files{display:flex;flex-wrap:wrap;gap:8px 14px;margin-top:8px}nav.files a{font-size:.9rem}
@media(max-width:700px){thead{display:none}table,tbody,tr,td{display:block;width:100%}tr{background:var(--card);border:1px solid var(--line);border-radius:14px;margin:0 0 10px;padding:8px 10px}
td{border:0;padding:4px 0}td[data-l]::before{content:attr(data-l) ": ";color:var(--mute);font-size:.85rem}}
@media(min-width:700px){.hero{grid-template-columns:repeat(4,1fr)}.tiles{grid-template-columns:repeat(4,1fr)}.split{grid-template-columns:1fr 1fr}.tools{grid-template-columns:2fr 1fr 1fr}}
</style></head><body><main>
<h1>تقرير فهرس Shizuku</h1>
<div class="status">@@STATUS@@ <time dir="ltr">@@DATE@@</time></div>
<section class="hero">@@HERO@@</section>
<div class="split">
<section class="panel"><h2 style="margin-top:0">نوع الاعتماد على Shizuku</h2>@@ROLEBAR@@</section>
<section class="panel"><h2 style="margin-top:0">حالة السورس</h2>@@KINDBAR@@</section>
</div>
@@GROUPS@@
<h2>التطبيقات المنشورة</h2>
<div class="tools">
<input id="query" aria-label="ابحث" placeholder="ابحث بالاسم أو الحزمة">
<select id="role" aria-label="نوع الاعتماد"><option value="">كل الأنواع</option><option value="mandatory">إلزامي</option><option value="optional">اختياري</option><option value="secondary">ثانوي</option></select>
<select id="kind" aria-label="حالة السورس"><option value="">كل حالات السورس</option><option value="open_source">مفتوح المصدر</option><option value="source_available">سورس متاح</option><option value="source_unverified">سورس غير مؤكد</option><option value="no_source_found">بلا سورس علني</option></select>
</div>
<p id="visible"></p>
<table><thead><tr><th>التطبيق</th><th>نوع الاعتماد</th><th>السورس</th><th>الإصدار</th><th>الروابط</th></tr></thead><tbody>@@ROWS@@</tbody></table>
<h2>ملفات البيانات</h2><nav class="files" dir="ltr" aria-label="JSON">@@NAV@@</nav>
</main>
<script>
const q=document.getElementById('query'),role=document.getElementById('role'),kind=document.getElementById('kind'),shown=document.getElementById('visible');
function filter(){let n=0;const t=q.value.trim().toLowerCase();for(const r of document.querySelectorAll('tbody tr')){r.hidden=!(r.textContent.toLowerCase().includes(t)&&(!role.value||role.value===r.dataset.role)&&(!kind.value||kind.value===r.dataset.kind));if(!r.hidden)n++;}shown.textContent='النتائج: '+n;}
q.addEventListener('input',filter);role.addEventListener('change',filter);kind.addEventListener('change',filter);filter();
</script></body></html>"""


def render(out, stats, apps):
    esc = html.escape

    def link(url, label):
        u = urlparse(url or '')
        ok = u.scheme == 'https' and u.netloc in {'github.com', 'release-assets.githubusercontent.com',
                                                  'objects.githubusercontent.com'}
        return f'<a href="{esc(url)}" rel="noopener noreferrer">{esc(label)}</a>' if ok else ''

    rows = []
    for x in apps:
        role = x.get("shizukuRole") or ""
        kind = x.get("sourceType") or ""
        rows.append(
            f'<tr data-role="{esc(role)}" data-kind="{esc(kind)}">'
            f'<td><strong>{esc(x["name"])}</strong><small dir="ltr">{esc(x["package"])}</small></td>'
            f'<td data-l="نوع الاعتماد"><span class="badge r-{esc(role)}">{esc(ROLE_AR.get(role, role))}</span></td>'
            f'<td data-l="السورس">{esc(KIND_AR.get(kind, kind))}</td>'
            f'<td data-l="الإصدار" dir="ltr">{esc(x.get("releaseTag") or x.get("version") or "")}</td>'
            f'<td>{link(x.get("releaseUrl"), "الإصدار")} {link((x.get("apk") or {}).get("download"), "APK")}</td></tr>')

    count = stats['sourceTypes']
    roles = stats.get('roles', {})
    results = stats.get('results', {})
    docs = stats.get('githubDocs', {}) if isinstance(stats.get('githubDocs'), dict) else {}

    def tile(label, value):
        return f'<div class="tile"><strong>{esc(str(value))}</strong><span>{esc(label)}</span></div>'

    def bar(parts):
        total = sum(v for _, v, _ in parts) or 1
        segs = ''.join(f'<i style="width:{v * 100 / total:.2f}%;background:{c}"></i>' for _, v, c in parts if v)
        legend = ''.join(f'<span><span class="dot" style="background:{c}"></span>{esc(k)} <b>{v}</b></span>'
                         for k, v, c in parts)
        return f'<div class="bar">{segs}</div><div class="legend">{legend}</div>'

    def group(title, tiles):
        return f'<h2>{esc(title)}</h2><section class="tiles">{"".join(tile(k, v) for k, v in tiles)}</section>'

    hero = ''.join((tile('إجمالي التطبيقات', stats['totalApps']), tile('تطبيقات جديدة', stats['newApps']),
                    tile('تحتاج مراجعة', stats['reviewEntries']), tile('فالطابور', docs.get('queue', 0))))
    role_bar = bar([('إلزامي', roles.get('mandatory', 0), '#7cf0c8'), ('اختياري', roles.get('optional', 0), '#7cb8ff'),
                    ('ثانوي', roles.get('secondary', 0), '#d3a6ff')])
    kind_bar = bar([('مفتوحة المصدر', count.get('open_source', 0), '#7cf0c8'),
                    ('سورس متاح', count.get('source_available', 0), '#7cb8ff'),
                    ('غير مؤكد', count.get('source_unverified', 0), '#ffd479'),
                    ('بلا سورس علني', count.get('no_source_found', 0), '#ff9b9b')])
    groups = (group('هذا التشغيل', [('مستودعات فُحصت', stats['checked']), ('أُضيفت للفهرس', results.get('indexed', 0)),
                                    ('بلا تغيير', results.get('unchanged', 0)),
                                    ('بلا APK مستقر', results.get('no_release_apk', 0))]) +
              group('قيد المتابعة', [('APK موثق قيد المراجعة', stats.get('pendingVerifiedDownloads', 0)),
                                     ('إصدارات تجريبية', stats.get('betaVerifiedBuilds', 0)),
                                     ('مستودعات معروفة', stats.get('knownRepositories', 0)),
                                     ('طلبات API', stats.get('apiRequests', 0))]))
    names = ('catalog.json', 'report.json', 'runs.json', 'review.json', 'fdroid-review.json', 'izzy-review.json',
             'open-source.json', 'no-source-found.json', 'source-unverified.json')
    nav = ' '.join(f'<a href="{n}">{n}</a>' for n in names)
    done = stats['bootstrapComplete']
    status = f'<span class="pill {"ok" if done else "wait"}">{"اكتمل المرور الأول" if done else "الفهرسة الأولى ما زالت جارية"}</span>'
    vals = {'STATUS': status, 'DATE': esc(str(stats['at'])[:19].replace('T', ' ') + ' UTC'), 'HERO': hero,
            'ROLEBAR': role_bar, 'KINDBAR': kind_bar, 'GROUPS': groups, 'NAV': nav, 'ROWS': ''.join(rows)}
    page = re.sub(r'@@([A-Z]+)@@', lambda m: vals[m[1]], PAGE)
    (out / 'index.html').write_text(page)
