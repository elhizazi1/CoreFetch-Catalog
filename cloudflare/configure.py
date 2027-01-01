"""Prepare the data branch for Cloudflare: Worker code, wrangler.jsonc and static site files."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

source, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
env = os.environ
d1 = env.get('COREFETCH_D1_ID', '')
if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', d1):
    sys.exit('Variable COREFETCH_D1_ID is missing or is not a D1 database id (xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx).')
name = env.get('COREFETCH_WORKER_NAME') or 'corefetch-catalog'
if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}', name):
    sys.exit('Variable COREFETCH_WORKER_NAME must be lowercase letters, digits and dashes.')
admin = env.get('COREFETCH_ADMIN_GITHUB_ID', '')
if not re.fullmatch(r'[1-9][0-9]*', admin):
    sys.exit('Variable COREFETCH_ADMIN_GITHUB_ID must be the numeric GitHub id of the administrator.')
modes = {}
for key in ('COREFETCH_FAST_RELEASE_MODE', 'COREFETCH_DISCOVERY_MODE'):
    modes[key] = env.get(key) or 'observe'
    if modes[key] not in ('observe', 'live'):
        sys.exit(key + ' must be observe or live.')
for required in ('state.json', 'public/catalog.json'):
    if not (target / required).is_file():
        sys.exit('The data branch has no ' + required + '. Run the "Seed data" workflow first.')

config = (source / 'cloudflare/wrangler.template.jsonc').read_text()
# Cron triggers are off by default: the Workers Free plan allows only 5 per account.
# Set COREFETCH_CRONS=on (needs free slots or Workers Paid) to run the scheduled jobs.
cron_flag = (env.get('COREFETCH_CRONS') or 'off').strip().lower()
if cron_flag not in ('on', 'off'):
    sys.exit('Variable COREFETCH_CRONS must be on or off.')
crons = '["27 */2 * * *", "* * * * *"]' if cron_flag == 'on' else '[]'
for key, value in {'__CRONS__': crons, '__WORKER__': name, '__FAST_MODE__': modes['COREFETCH_FAST_RELEASE_MODE'],
                   '__DISCOVERY_MODE__': modes['COREFETCH_DISCOVERY_MODE'], '__REPOSITORY__': env['GITHUB_REPOSITORY'],
                   '__ADMIN_ID__': admin, '__D1_ID__': d1}.items():
    config = config.replace(key, value)
json.loads(config)
(target / 'wrangler.jsonc').write_text(config)
for path in sorted((source / 'cloudflare/worker').glob('corefetch-*.mjs')):
    shutil.copyfile(path, target / path.name)
public = target / 'public'
for asset in ('store.css', 'bootstrap.js', 'store.js', 'catalog-ads.js', 'ar.json', 'en.json', 'zh.json', 'corefetch-icon.png',
              'corefetch-social.png', 'robots.txt', 'sitemap.xml', 'privacy.css', 'usage.html', 'about.html', 'contact.html'):
    shutil.copyfile(source / 'site' / asset, public / asset)
if not (public / 'index.html').exists():
    shutil.copyfile(source / 'site/index.html', public / 'index.html')
import json
_rw = public / 'release-watch.json'
_checked = None
if _rw.exists():
    _checked = json.loads(_rw.read_text(encoding='utf-8')).get('metadataChecked')
subprocess.run([sys.executable, str(source / 'site/publish_details.py'), str(public)], check=True)
if _checked is not None:
    _data = json.loads(_rw.read_text(encoding='utf-8'))
    _data['metadataChecked'] = _checked
    _rw.write_text(json.dumps(_data, ensure_ascii=True, separators=(',', ':')), encoding='utf-8')
