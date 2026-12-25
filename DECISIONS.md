# CoreFetch: decisions that must not be lost

Approved behaviour. Check this list before changing the app, the bot or the web store, and add a line whenever something new is agreed.

## Store sections and buttons
- Stable and verified entries: normal Install / Open / Update.
- Unconfirmed entries (`sectionKind == "pending"`): "Install" button. Counts as installed only if the installed app's label also resembles the entry's name (#44).
- Beta / pre-release entries (`sectionKind == "beta"`): "Download APK" with a warning. An installed Beta shows Open / Uninstall, with the APK download as a secondary button.
- Entry with no APK: disabled "Unavailable" button.
- The "unconfirmed" and "beta" sections come from the supplement inside the store home page (`cfPendingData`). If they vanish, check that fetch first (size and timeout), not the sections code.

## Catalog / bot
- CoreFetch indexes and inspects APKs from releases. It never builds or hosts apps. VirusTotal results are guidance only; the user decides.
- Catalog fields are only added, never renamed (`tools/catalog_contract.py`).
- Role of an app comes from the APK evidence or a reviewed submission (`/approve URL role` in CoreFetch-Community, or `submissions/curated-*.json`). A reviewed role needs a role word.
- Reproducible builds: the bot reads the optional `reproducible` field of shizu_store.json (`true` or `{"url": "https://proof"}`) and publishes `reproducible: {status: declared, source: developer, url}` only when the publisher file matched the APK package. A matching rbtlog check was tried: the public obfusk index (772 APKs) shared no SHA-256 with our catalog, so it is not implemented. Revisit if a larger log becomes reachable.
- Planned for 2.5.4 (done in the bot and web, app card exists): optional reproducibility field in shizu_store.json ("Declared by the developer"), plus external evidence from rbtlog / F-Droid logs matched by APK SHA-256, always attributed to its source and never presented as verified by CoreFetch.

## Releases
- The version number does not change until that version is published. 2.5.3 is published; the working version is 2.5.4 / 15 and collects reports in CHANGES-2.5.4.md. Fixes go into the same version. Build once at the end on GitHub.
