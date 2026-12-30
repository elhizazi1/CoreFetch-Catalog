"""Run the selected trusted scanner and record the exact bounded dispatch plan."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from discovery_batch import names
from fast_release import batch_targets
from release_channels import preview_channels


def main():
    stage, baseline=sys.argv[1:]
    source=os.environ.get('CF_SOURCE')
    raw_releases=os.environ.get('CF_RELEASES','')
    raw_discovery=os.environ.get('CF_DISCOVERY','')
    limit=1050
    if source=='full-scan' and not raw_releases and not raw_discovery:
        kind='full'
        repos=()
        limit=45*60
        args=['community_seed.py','--workspace',stage,'--minutes','25','--fdroid','--izzy',
              '--docs-discovery','--provider-scan','--beta-and-pending-downloads']
    elif source=='cloudflare-fast-release' and raw_releases and not raw_discovery:
        kind='release'
        repos=tuple(slug+('@'+sha if sha else '') for slug,sha in batch_targets(raw_releases))
        args=['fast_release.py','--workspace',stage,'--repo',','.join(repos)]
    elif source=='preview-release' and raw_releases and not raw_discovery:
        kind='preview'
        targets=batch_targets(raw_releases)
        if len(targets)!=1 or targets[0][1] or not preview_channels(targets[0][0]):
            return 1
        repos=(targets[0][0],)
        args=['preview_refresh.py','--workspace',stage,'--repo',repos[0]]
    elif source=='cloudflare-discovery' and raw_discovery and not raw_releases:
        kind='discovery'
        repos=names(raw_discovery)
        args=['discovery_batch.py','--workspace',stage,'--repos',','.join(repos),'--published',baseline]
    else:
        return 1
    (Path(stage)/'plan.json').write_text(json.dumps({'kind':kind,'repos':list(repos)}))
    safe={'PATH','LANG','LC_ALL','HOME','GH_TOKEN','COREFETCH_REQUIRE_APK_SIGNATURE',
          'COREFETCH_GITLAB','COREFETCH_GITLAB_TOKEN','VIRTUAL_ENV','JAVA_HOME','ANDROID_HOME','ANDROID_SDK_ROOT'}
    env={k:v for k,v in os.environ.items() if k in safe}
    return subprocess.run([sys.executable,str(ROOT/args[0]),*args[1:]],env=env,check=False,timeout=limit).returncode


if __name__=='__main__':
    raise SystemExit(main())
