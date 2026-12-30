"""Explicit, package-and-certificate-pinned promotion of an auxiliary stable APK.

This is not a general permission to change catalog membership. An approved
auxiliary APK can join its existing publisher only from the same verified
stable release as a retained non-auxiliary package. All other additions still
require ordinary discovery or an approved migration.
"""
import re
from apk_signatures import verified_signers
from experimental_releases import BETA, signed_release_asset, exact_github
from release_channels import stable_channel


def approved_auxiliary(row, repo, retained):
    if not isinstance(row, dict) or str(row.get('repository','')).casefold()!=repo.casefold():
        return False
    rule = stable_channel(repo, row.get('package'))
    if not rule or row.get('name')!=rule['name'] or row.get('distribution','github') not in ('github',None,''):
        return False
    tag=row.get('releaseTag')
    apk=row.get('apk')
    version=row.get('versionName')
    code=row.get('versionCode')
    if (not isinstance(tag,str) or not isinstance(version,str) or BETA.search(version) or
            type(code) is bool or not str(code).isdigit() or int(code)<=0 or
            row.get('shizukuRole') not in ('mandatory','optional','secondary') or
            not isinstance(apk,dict) or apk.get('name')!=rule['asset'] or
            not isinstance(apk.get('sha256'),str) or not re.fullmatch('[a-f0-9]{64}',apk['sha256']) or
            verified_signers(apk)!=(rule['signerSha256'],) or
            not signed_release_asset(repo,tag,apk) or
            not exact_github(row.get('releaseUrl'),repo,'releases/tag/'+tag)):
        return False
    # The same repository, release, publication time and verified primary
    # package must be retained. Never import an auxiliary APK from an unrelated tag.
    return any(isinstance(peer,dict) and peer.get('package')!=row.get('package')
               and not stable_channel(repo,peer.get('package'))
               and str(peer.get('repository','')).casefold()==repo.casefold()
               and peer.get('distribution','github') in ('github',None,'')
               and peer.get('releaseTag')==tag
               and peer.get('releaseUrl')==row.get('releaseUrl')
               and peer.get('publishedAt') and peer.get('publishedAt')==row.get('publishedAt')
               and verified_signers(peer.get('apk'))
               for peer in retained)


def supersedes_preview(stable, preview):
    """Retire only an approved auxiliary preview that has become stable.

    Standard beta releases stay available to testers, even when the stable
    build shares their Android version code.
    """
    if not isinstance(stable,dict) or not isinstance(preview,dict):
        return False
    repo=str(stable.get('repository',''))
    pkg=stable.get('package')
    rule=stable_channel(repo,pkg)
    if (not rule or preview.get('package')!=pkg or
            str(preview.get('repository','')).casefold()!=repo.casefold() or
            preview.get('betaRelease') is not True or
            not str(preview.get('releaseTag','')).startswith(rule['tagPrefix']) or
            stable.get('distribution','github') not in ('github',None,'') or
            not stable.get('releaseTag') or
            verified_signers(stable.get('apk'))!=(rule['signerSha256'],) or
            verified_signers(preview.get('apk'))!=(rule['signerSha256'],)):
        return False
    code=stable.get('versionCode')
    previous=preview.get('versionCode')
    return (not isinstance(code,bool) and not isinstance(previous,bool)
            and str(code).isdigit() and str(previous).isdigit() and int(code)>=int(previous)>0)
