# Auxiliary release channels

CoreFetch normally selects the newest eligible stable release and one verified
beta release for each GitHub repository. A publisher may distribute another
Android package from the same repository under a separate, explicitly approved
tag namespace. The catalog maintainer records that namespace in
`ops/auxiliary_release_channels.json`. Repositories without a rule have
unchanged release discovery behavior. The filter applies before both the normal
and fast-release verification paths; it does not alter any existing catalog
records, bypass signature verification, or ban a package from other independent
distribution feeds.

For ShizuCoreFetch, the standard stable and beta releases continue to use tags
such as `v2.5.4` and `v2.5.5-beta.5`. The separate FOSS package uses the
`foss-v` namespace (for example `foss-v2.5.5-preview.1`) and may publish its APK
as `app-foss.apk`. Its GitHub preview is a prerelease and is distributed
independently of the standard catalog entry. FOSS can be indexed separately
from its official F-Droid distribution once available.

## Displaying verified auxiliary previews

A repository may declare an explicit `previewChannels` entry inside its existing
auxiliary release rule. Its tag prefix, exact APK file name, package name and
approved signing certificate are verified independently of the standard beta.
The standard preview and the auxiliary FOSS preview are displayed as separate
entries in the experimental section; neither can replace a stable app.

To refresh both without a full catalog scan, use **CoreFetch catalog batches**
on main with:

- `trigger_source: preview-release`
- `fast_release_repo: elhizazi1/ShizuCoreFetch`
- `publish_fast_release: true`
- Leave discovery and full-scan inputs empty/false.

The scanner verifies the downloads, SHA-256, manifest package, Shizuku usage and
signing certificates. The sealed checkpoint writer only applies the preview
records and refreshes the existing public preview payload. All stable app rows,
provider records, moderation and unrelated repository state are preserved.
Regular full scans also refresh the approved preview channels.
