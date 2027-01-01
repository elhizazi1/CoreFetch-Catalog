# Web advertising: no-DNS activation

Use the existing public catalog `https://corefetch.siwane.xyz` and existing distinct Worker origin `https://corefetch-catalog.siwane.workers.dev` for authenticated administration. No new DNS record, custom domain, Worker or D1 database is needed.

1. Deploy with ad flags absent. Verify the public domain reaches the Worker with its actual URL. If a reverse proxy rewrites URLs to the Worker alias, it must independently deny every privileged `/panelads/*` path. Never enable third-party scripts on a host that can render authenticated panel content.
2. The active Worker homepage was verified but panel routes currently return 404. Configure and confirm panel OAuth callback `https://corefetch-catalog.siwane.workers.dev/panelads/callback` in the existing panel OAuth registration, without changing Android OAuth. 
3. Set the public Worker's plain variables `COREFETCH_ADMIN_ORIGIN=https://corefetch-catalog.siwane.workers.dev` and `COREFETCH_ADMIN_ISOLATED=true`. Verify fresh panel login and logout on the Worker alias. Old sessions cannot authenticate with new host-namespaced hashes. Public `/panelads` clears legacy cookies and safely navigates the browser to the admin origin; other public admin paths must return 404. Native bearer-authenticated moderation remains, but browser requests to privileged moderation routes fail. Public catalog, auth, reviews and approved ad metadata APIs remain intact.
4. Verify `/panelads/login`, `/panelads/comments`, `/panelads/assets/panel.js` and mutations fail at the public host; confirm the Worker alias never serves ad-enabled HTML.
5. Verify existing publisher/manual units, Auto Ads subdomain exclusion, seller authorization, and published Google-certified Privacy & messaging configuration for this catalog. Set `COREFETCH_ADS_CONSENT_READY=true` only after verification. The Google consent flow is used; flags don't themselves configure a CMP or establish user consent.
6. Finally set `COREFETCH_WEB_ADS_ENABLED=true`. The exact verified admin origin and all three readiness variables are required. Existing Wrangler `keep_vars=true` preserves owner-configured flags, deliberately omitted from committed configuration.

If the migration or consent check fails, leave ads disabled. To roll back isolation, disable ads and verify provider scripts are absent first.

Manual placements use only publisher `ca-pub-8266760443476569`, existing home unit `5428029294` and details unit `2007659033`. The four designated public HTML routes use a fresh CSP nonce per response. No ads are enabled on the administrative origin, docs or unrelated pages. QA uses simulated provider scripts exclusively.

References: [Google AdSense CSP](https://support.google.com/adsense/answer/16283098), [CMP requirements](https://support.google.com/adsense/answer/13554116), [Privacy & messaging](https://support.google.com/adsense/answer/10924669), [Cloudflare asset routing](https://developers.cloudflare.com/workers/static-assets/routing/worker-script/), [ads.txt](https://support.google.com/adsense/answer/12171612).
