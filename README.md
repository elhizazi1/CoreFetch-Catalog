# CoreFetch Catalog

[العربية](README.ar.md) · [Web store](https://corefetch.siwane.xyz/) · [Android app](https://github.com/elhizazi1/ShizuCoreFetch/releases/latest) · [Suggest an app](https://github.com/elhizazi1/CoreFetch-Community/issues/new?template=suggest.yml)

CoreFetch is a free, independent catalog of Android apps that work with [Shizuku](https://shizuku.rikka.app/). Every listed app is classified from its own APK: the manifest and the compiled code are inspected, and repository topics are only used to discover projects. The catalog links to each publisher's own release; CoreFetch does not host APKs.

This repository is the catalog backend: the scanner, the published data format, the web store and the Cloudflare Worker that serves them.

## What is in this repository

| Part | Where | What it does |
| --- | --- | --- |
| Scanner bot | `bot.py`, `*.py`, `ops/` | Discovers repositories, downloads stable APKs, checks signatures and Shizuku usage, writes the catalog. |
| Web store | `site/` | Static store pages (list, details, usage, about, contact, privacy) built on the catalog. |
| Worker | `cloudflare/` | Cloudflare Worker and D1: serves the site, watches releases, dispatches scans, optional moderation panel. |
| Contract tool | `tools/catalog_contract.py` | Compares two catalogs and fails if a key or field was lost. |
| Tests | `tests/`, `cloudflare/worker/*.test.mjs` | Python and Node test suites run on every push. |

Published data lives on the `shizuku-catalog-data` branch (written by GitHub Actions only). `main` holds the code.

## Sources

Apps are collected from GitHub releases, GitLab releases, F-Droid and IzzyOnDroid. Apps that are only available on Google Play are listed from community submissions and link to the store page. Each app is identified by the pair `package` and `distribution` (empty for GitHub, otherwise `fdroid`, `izzy`, `google_play` or `gitlab`).

## The catalog format

`public/catalog.json` has the keys `schemaVersion`, `generatedAt`, `apps` and `providers`. Field names are a stable contract used by the Android app: they are never renamed, and `tools/catalog_contract.py compare OLD NEW` is the judge.

```bash
python tools/catalog_contract.py describe public/catalog.json
python tools/catalog_contract.py compare old.json new.json   # exit 1 on a breaking change
```

## How Shizuku apps are classified

1. The release APK is downloaded and its manifest is read (`ShizukuProvider`, Shizuku API permissions).
2. The compiled code is searched for real Shizuku calls (permission request, binder, user service).
3. Matching source code is used as supporting evidence.
4. The result is `mandatory`, `optional`, `secondary`, or it is held for review. An app that only bundles the library without using it is not listed.

Role declarations are accepted from the publisher's `shizu_store.json` (only when usage is verified) or from a reviewed community submission. See [`examples/`](examples/) for the file formats.

Localized release notes can be supplied in the root `changelog` and `locales.<language>.changelog` of `shizu_store.json`. Include the matching Android `version_name` and `version_code`. The catalog carries these notes with their version identity; clients must ignore a translation when it does not match the selected APK release. A missing translation falls back to the original release notes.

## Suggest an app

Open an issue in [CoreFetch-Community](https://github.com/elhizazi1/CoreFetch-Community). After a maintainer approves it with `/approve https://github.com/OWNER/REPO [mandatory|optional|secondary]`, the bot scans it first. When the maintainer states the dependency type, it is recorded as a human review.

## Run your own instance

You need a GitHub repository, a Cloudflare account (the free plan is enough) and about thirty minutes.

1. Create a repository from this code and enable Actions with read and write workflow permissions.
2. In Cloudflare, create a D1 database and run `cloudflare/worker/moderation.sql` in its console.
3. Add the repository settings below, then run **Seed from zip** once (it creates the `shizuku-catalog-data` branch from `seed-data.zip`) and **CoreFetch Storefront**.
4. In Cloudflare, import the repository with `shizuku-catalog-data` as the production branch and `npx wrangler deploy` as the deploy command.
5. Add the Worker secret `COREFETCH_GITHUB_TOKEN`: a fine-grained token limited to this repository with Actions (read and write), Contents (read) and Metadata (read).
6. Run **CoreFetch Shizuku catalog** with `trigger_source=full-scan` and `publish_full_scan=true`.

| Kind | Name | Value |
| --- | --- | --- |
| Variable | `COREFETCH_WRITES` | `true` |
| Variable | `COREFETCH_WORKER_NAME` | Worker name, lowercase letters, digits and dashes |
| Variable | `COREFETCH_D1_ID` | D1 database id |
| Variable | `COREFETCH_ADMIN_GITHUB_ID` | numeric GitHub id of the administrator |
| Variable | `COREFETCH_CRONS` | `on` or `off` (the free plan allows 5 cron triggers per account; `on` uses 2) |
| Variable | `COREFETCH_FAST_RELEASE_MODE`, `COREFETCH_DISCOVERY_MODE` | `observe` (watch only) or `live` |
| Variable | `COREFETCH_GITLAB` | `true` to scan GitLab (optional) |
| Secret | `COREFETCH_CHECKPOINT_KEY` | 32 random bytes, base64 encoded (44 characters) |
| Secret | `COREFETCH_GITLAB_TOKEN` | GitLab token with `read_api` (optional) |

Optional Worker secrets enable the moderation panel (`PANEL_GITHUB_CLIENT_ID`, `PANEL_GITHUB_CLIENT_SECRET`, `PANEL_ORIGIN`) and sign-in with comments (`FIREBASE_*`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_APP_CLIENT_ID`). Release watching and discovery use the Worker cron triggers when `COREFETCH_CRONS` is `on` and the modes are `live`.

Never commit tokens, `.env` or `.dev.vars` files. Secrets belong in GitHub Actions secrets and Cloudflare Worker secrets only.

## Develop

```bash
python -m pip install -r requirements.txt
COREFETCH_VERIFY_APK_SIGNATURE=0 python -m unittest discover -s tests -q
node --test tests/*.test.cjs cloudflare/worker/*.test.mjs
```

Changes to the catalog output must keep `tools/catalog_contract.py compare` passing against the published catalog.

## Security

Please report vulnerabilities privately through GitHub's **Report a vulnerability** option on this repository rather than in a public issue.

## License

Licensed under the [Apache License, Version 2.0](LICENSE).
