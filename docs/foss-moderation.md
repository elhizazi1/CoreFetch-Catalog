# Public moderation policy for FOSS clients

The ShizuCoreFetch FOSS edition does not use the Firebase SDK. Its catalog receives the maintainer-approved blocked listing IDs in the same public `catalog.json` response as the application records. No additional per-device moderation request is needed.

The optional root-level `moderation` object has versioned structure:

```json
{
  "schemaVersion": 1,
  "blockedAppIds": []
}
```

The list contains normalized **catalog listing IDs** (the application's `appId`), not moderation reasons or user accounts. An explicitly confirmed empty array means that no listing is currently blocked. A missing policy is not equivalent to an empty policy.

Maintainers can publish a complete, reviewed list using the **Publish FOSS moderation policy** workflow. It writes only the moderation object and catalog generation timestamp on the existing data branch; no application rows, scan state, APK metadata, or VirusTotal data are modified. Existing full scan, discovery, targeted release and migration writers preserve the policy. The workflow does not run a scanner.

Keep the published snapshot synchronized with active app bans in the standard moderation panel whenever a ban is added, removed or expires. The standard moderation mechanism is unchanged. FOSS clients consume the policy when their catalog refreshes. This is not an independent malware verdict.

A FOSS client must refuse a new catalog with absent or malformed moderation data rather than interpreting it as an unblocked catalog.
