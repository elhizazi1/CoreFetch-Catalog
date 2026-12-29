# Reviewed package identity migrations

CoreFetch treats an Android application ID as an installation identity. Changing it is not an ordinary application update, even if the new application comes from the same repository. The existing discovery and release-verification guards remain unchanged.

A repository maintainer can report a package rename in an issue. Catalog maintainers review the upstream repository identity, the old and new application IDs, the official release, and the APK signing certificates and SHA-256 digests. An approved case is recorded in [the migration registry](../ops/approved_package_migrations.json). The registry records a specific transition, not a permanent exception for a publisher.

## Review policy

- Verify ownership and the developer's migration statement.
- Verify the manifest identity and signing certificates of the official APKs.
- Pin the repository ID, versions, old APK and exact new APK asset set.
- Keep the normal scanner's source and APK verification requirements.
- Keep the existing listing if any verification, checkpoint or package-collision check fails.

The **Approved package migration** workflow takes an approved migration ID. Its default preview mode performs all verification, including the public projection, without publishing. A separate run with publication enabled repeats verification, seals the candidate to the workflow attempt, and applies the change only if the data checkpoint has not changed. It replaces exactly one public listing and its matching internal repository record. The workflow does not perform a full scan.

If the latest upstream release changes, the registry entry must be reviewed again. Unapproved package changes continue to be rejected. The new package is a separate Android installation, not an in-place upgrade of the old package; app data migration is controlled by the upstream application.
