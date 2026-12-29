# CoreFetch Catalog

[English](README.md) · [متجر الويب](https://corefetch.siwane.xyz/) · [تطبيق أندرويد](https://github.com/elhizazi1/ShizuCoreFetch/releases/latest) · [اقترح تطبيقاً](https://github.com/elhizazi1/CoreFetch-Community/issues/new?template=suggest.yml)

CoreFetch فهرس مجاني ومستقل لتطبيقات أندرويد التي تعمل مع [Shizuku](https://shizuku.rikka.app/). يُصنَّف كل تطبيق من ملف APK نفسه: يُفحص المانيفست والكود، ولا تُستخدم وسوم المستودعات إلا لاكتشاف المشاريع. يربط الفهرس بإصدار الناشر نفسه ولا يستضيف ملفات APK.

هذا المستودع هو الواجهة الخلفية للفهرس: البوت الذي يفحص التطبيقات، وصيغة البيانات المنشورة، ومتجر الويب، وCloudflare Worker الذي يخدمها.

## محتويات المستودع

| الجزء | المكان | وظيفته |
| --- | --- | --- |
| بوت الفحص | `bot.py` و`*.py` و`ops/` | يكتشف المستودعات، ينزّل APK المستقر، يتحقق من التوقيع واستخدام Shizuku ويكتب الفهرس. |
| متجر الويب | `site/` | صفحات المتجر الثابتة (القائمة، التفاصيل، الاستخدام، من نحن، اتصل بنا، الخصوصية). |
| Worker | `cloudflare/` | Cloudflare Worker وD1: يخدم الموقع، يراقب الإصدارات ويشغّل الفحص، ولوحة إشراف اختيارية. |
| أداة العقد | `tools/catalog_contract.py` | تقارن فهرسين وتفشل إذا فُقد مفتاح أو حقل. |
| الاختبارات | `tests/` و`cloudflare/worker/*.test.mjs` | تعمل عند كل push. |

البيانات المنشورة في الفرع `shizuku-catalog-data` (تكتبها GitHub Actions فقط)، والكود في `main`.

## المصادر

تُجمع التطبيقات من إصدارات GitHub وGitLab ومن F-Droid وIzzyOnDroid. أما التطبيقات المتوفرة فقط على Google Play فتُدرج من اقتراحات المجتمع وتربط بصفحة المتجر. يُعرَّف كل تطبيق بالزوج `package` و`distribution` (فارغ لـ GitHub، وإلا `fdroid` أو `izzy` أو `google_play` أو `gitlab`).

## صيغة الفهرس

الملف `public/catalog.json` فيه المفاتيح `schemaVersion` و`generatedAt` و`apps` و`providers`. أسماء الحقول عقد ثابت يعتمد عليه تطبيق أندرويد ولا تُغيَّر أبداً، والحَكَم هو `tools/catalog_contract.py compare OLD NEW`.

```bash
python tools/catalog_contract.py describe public/catalog.json
python tools/catalog_contract.py compare old.json new.json   # exit 1 on a breaking change
```

## كيف تُصنَّف تطبيقات Shizuku

1. يُنزَّل APK الإصدار ويُقرأ المانيفست (`ShizukuProvider` وصلاحيات واجهة Shizuku).
2. يُبحث في الكود المصرَّف عن استدعاءات Shizuku الفعلية (طلب الصلاحية، binder، user service).
3. يُستعمل الكود المصدري المطابق كدليل داعم.
4. النتيجة `mandatory` أو `optional` أو `secondary`، أو تُحجز للمراجعة. التطبيق الذي يضمّن المكتبة دون استخدامها لا يُدرج.

تُقبل تصريحات الدور من ملف `shizu_store.json` عند الناشر (فقط إذا تحقق الاستخدام) أو من اقتراح مجتمعي مُراجَع. صيغ الملفات في [`examples/`](examples/).

يمكن للناشر توفير ملاحظات الإصدار في الحقل `changelog` وفي `locales.<language>.changelog` من ملف `shizu_store.json`، مع قيمتي `version_name` و`version_code` المطابقتين لإصدار APK. يرفق الفهرس هوية الإصدار بالترجمة، ولا تُعرض ترجمة غير مطابقة للإصدار المحدد. عند غياب الترجمة تُعرض ملاحظات الإصدار الأصلية.

## اقتراح تطبيق

افتح Issue في [CoreFetch-Community](https://github.com/elhizazi1/CoreFetch-Community). بعد موافقة أحد المشرفين بالتعليق `/approve https://github.com/OWNER/REPO [mandatory|optional|secondary]` يفحصه البوت أولاً. وإذا حدّد المشرف نوع الاعتماد يُسجَّل كمراجعة بشرية.

## تشغيل نسختك الخاصة

تحتاج مستودع GitHub وحساب Cloudflare (الخطة المجانية تكفي) ونحو ثلاثين دقيقة.

1. أنشئ مستودعاً من هذا الكود وفعّل Actions بصلاحية القراءة والكتابة.
2. في Cloudflare أنشئ قاعدة D1 ونفّذ `cloudflare/worker/moderation.sql` في وحدة التحكم.
3. أضف إعدادات المستودع الموضحة أدناه، ثم شغّل **Seed from zip** مرة واحدة (ينشئ فرع `shizuku-catalog-data` من `seed-data.zip`) و**CoreFetch Storefront**.
4. في Cloudflare استورد المستودع، فرع الإنتاج `shizuku-catalog-data` وأمر النشر `npx wrangler deploy`.
5. أضف سر الـWorker `COREFETCH_GITHUB_TOKEN`: توكن دقيق الصلاحيات محصور في هذا المستودع (Actions قراءة وكتابة، Contents قراءة، Metadata قراءة).
6. شغّل **CoreFetch Shizuku catalog** مع `trigger_source=full-scan` و`publish_full_scan=true`.

| النوع | الاسم | القيمة |
| --- | --- | --- |
| Variable | `COREFETCH_WRITES` | `true` |
| Variable | `COREFETCH_WORKER_NAME` | اسم الـWorker: حروف صغيرة وأرقام وشرطات |
| Variable | `COREFETCH_D1_ID` | معرّف قاعدة D1 |
| Variable | `COREFETCH_ADMIN_GITHUB_ID` | معرّف GitHub الرقمي للمشرف |
| Variable | `COREFETCH_CRONS` | `on` أو `off` (الخطة المجانية تسمح بـ5 كرونات للحساب؛ `on` يستهلك 2) |
| Variable | `COREFETCH_FAST_RELEASE_MODE` و`COREFETCH_DISCOVERY_MODE` | `observe` (مراقبة فقط) أو `live` |
| Variable | `COREFETCH_GITLAB` | `true` لفحص GitLab (اختياري) |
| Secret | `COREFETCH_CHECKPOINT_KEY` | 32 بايت عشوائية بترميز base64 (44 حرفاً) |
| Secret | `COREFETCH_GITLAB_TOKEN` | توكن GitLab بصلاحية `read_api` (اختياري) |

أسرار Worker الاختيارية تفعّل لوحة الإشراف (`PANEL_GITHUB_CLIENT_ID` و`PANEL_GITHUB_CLIENT_SECRET` و`PANEL_ORIGIN`) وتسجيل الدخول للتعليقات (`FIREBASE_*` و`GITHUB_CLIENT_ID` و`GITHUB_CLIENT_SECRET` و`GITHUB_APP_CLIENT_ID`). مراقبة الإصدارات والاكتشاف تعملان بكرون الـWorker حين تكون `COREFETCH_CRONS` بقيمة `on` والأوضاع `live`.

لا ترفع أي مفتاح أو ملف `.env` أو `.dev.vars` إلى المستودع. الأسرار مكانها GitHub Actions Secrets وCloudflare Worker Secrets فقط.

## التطوير

```bash
python -m pip install -r requirements.txt
COREFETCH_VERIFY_APK_SIGNATURE=0 python -m unittest discover -s tests -q
node --test tests/*.test.cjs cloudflare/worker/*.test.mjs
```

يجب أن تبقى أي تعديلات على مخرجات الفهرس ناجحة في `tools/catalog_contract.py compare` أمام الفهرس المنشور.

## الأمان

أبلغ عن الثغرات بشكل خاص عبر خيار **Report a vulnerability** في GitHub لهذا المستودع، لا في Issue عام.

## الرخصة

مرخّص بموجب [رخصة Apache الإصدار 2.0](LICENSE).
