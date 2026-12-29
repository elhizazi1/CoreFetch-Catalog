# Reviewed source migrations

A publisher can move an existing Android application from GitHub to GitLab without changing its Android application ID. CoreFetch does not infer publisher identity from a similar name or automatically follow an unverified replacement source.

A reviewed migration is recorded in [the source migration registry](../ops/approved_source_migrations.json). Each entry identifies the original listing, its exact original APK digest, an official archive of that binary, the new public GitLab project and release, the APK digest, the expected signing certificate, and the artwork paths. The default preview verifies the original and new APKs, matching release source, application identity, source license, publisher metadata and artwork. The previous listing is retained if any check fails.

The **Approved source migration** workflow accepts a registry ID. Publication requires an explicit second run with publication enabled, and the candidate is checked against the same catalog revision that was verified. Publication changes one listing; existing GitHub source history is retained internally. A preferred source marker prevents subsequent scans from reintroducing a duplicate or reverting to the retired download location. Future GitLab updates must still pass APK identity, signing and release checks.

The scanner's existing GitLab setting controls subsequent GitLab refreshes. As with normal catalog updates, the catalog links to the publisher's official APK and does not host it.
