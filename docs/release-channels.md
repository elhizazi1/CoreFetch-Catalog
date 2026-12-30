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
