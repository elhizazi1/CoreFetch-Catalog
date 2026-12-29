"""Reviewed package migrations, independent of normal catalog update guards.

Scan fresh upstream source/APKs in a read-only job, then apply the sealed
candidate against exactly the checkpoint it was scanned against.
"""
import argparse
import copy
import datetime as dt
import os
from pathlib import Path
import re
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "site")]
import bot
from apk_signatures import verified_signers, command
from build_public import build
from publish_details import release_index

REGISTRY = ROOT / "ops" / "approved_package_migrations.json"


class MigrationCase:
    """Explicit operator-reviewed data checked into the catalog repository."""
    def __init__(self, case_id, entry):
        require(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", case_id), "Invalid migration ID")
        self.case_id = case_id
        self.repo = entry["repository"]
        self.repo_id = entry["repository_id"]
        self.old = entry["old_package"]
        self.new = entry["new_package"]
        self.old_tag = entry["old_release"]
        self.tag = entry["new_release"]
        self.old_code = entry["old_version_code"]
        self.new_code = entry["new_version_code"]
        self.new_version = entry["new_version_name"]
        self.old_signers = tuple(sorted(set(entry["old_signers"])))
        self.new_signers = tuple(sorted(set(entry["new_signers"])))
        self.old_digest = entry["old_sha256"]
        self.name = entry["old_asset"]
        self.assets = {k: (v["size"], v["sha256"]) for k, v in entry["new_assets"].items()}
        self.prefix = f"https://github.com/{self.repo}/releases/download/"
        self.plan = {"kind": "reviewed_package_migration", "case": case_id,
                     "approval": entry}
        require(bot.REPO.fullmatch(self.repo) and self.repo_id.isdigit()
                and bot.ANDROID.fullmatch(self.old) and bot.ANDROID.fullmatch(self.new)
                and self.old != self.new
                and self.old_code.isdigit() and self.new_code.isdigit()
                and bool(self.assets) and 1 <= len(self.assets) <= 6,
                "Invalid approved package migration")
        for signer_set in (self.old_signers, self.new_signers):
            require(signer_set and all(re.fullmatch(r"[0-9a-f]{64}", s) for s in signer_set),
                    "Invalid reviewed signing certificates")
        require(re.fullmatch(r"[0-9a-f]{64}", self.old_digest), "Invalid reviewed old APK digest")
        for name, (size, digest) in self.assets.items():
            require(re.fullmatch(r"[A-Za-z0-9_.-]+\.apk", name) and type(size) is int
                    and size > 0 and re.fullmatch(r"[0-9a-f]{64}", digest),
                    "Invalid reviewed APK evidence")


def approved_case(case_id):
    data = bot.obj(REGISTRY)
    require(case_id in data, "Migration ID is not approved")
    return MigrationCase(case_id, data[case_id])


class MigrationRejected(ValueError):
    pass


def require(condition, msg):
    if not condition:
        raise MigrationRejected(msg)


def is_repo(case, app):
    return str(app.get("repository", "")).casefold() == case.repo.casefold()


def old_identity(case, app):
    apk = app.get("apk") or {}
    return (is_repo(case, app) and app.get("package") == case.old
            and (app.get("distribution") or "github") == "github"
            and app.get("releaseTag") == case.old_tag
            and str(app.get("versionCode")) == case.old_code
            and apk.get("name") == case.name
            and apk.get("download") == case.prefix + case.old_tag + "/" + case.name
            and (not apk.get("sha256") or apk.get("sha256") == case.old_digest)
            and (not apk.get("signerSha256Set") or verified_signers(apk) == case.old_signers))


def check_baseline(case, state, public):
    apps = public["apps"]
    require(isinstance(apps, list) and len(apps) >= 2, "Missing published catalog")
    old = [a for a in apps if a.get("package") == case.old]
    require(len(old) == 1 and old_identity(case, old[0]), "Old public package no longer matches")
    require(not any(a.get("package") == case.new for a in apps), "New package already exists")
    repos = state["repos"]
    row = repos.get(case.repo_id, {})
    require(row.get("repo", {}).get("name", "").casefold() == case.repo.casefold(), "Wrong repository identity")
    require(len(row.get("apps", [])) == 1 and old_identity(case, row["apps"][0]), "Old private package no longer matches")
    for rid, other in repos.items():
        if rid != case.repo_id:
            require(not any(a.get("package") in (case.old, case.new) for a in other.get("apps", [])),
                    "Package collision in private catalog")
    selected = state.get("selected") or {}
    require(not selected.get(case.new), "New package selection already exists")
    require(not selected.get(case.old) or str(selected[case.old]).casefold() == case.repo.casefold(), "Old package selected from another repository")
    return row


def validate_candidate(case, row):
    require(row.get("repo", {}).get("name", "").casefold() == case.repo.casefold(), "Scanned repository mismatch")
    require(row.get("state") == "indexed" and not row.get("retry"), "Incomplete scan")
    require(len(row.get("apps", [])) == 1, "Unexpected package membership")
    app = row["apps"][0]
    require(is_repo(case, app) and app.get("package") == case.new and app.get("releaseTag") == case.tag
            and app.get("versionName") == case.new_version and str(app.get("versionCode")) == case.new_code
            and app.get("publisherMetadataMatched") is True
            and app.get("shizukuRole") in ("mandatory", "optional", "secondary")
            and (app.get("distribution") or "github") == "github",
            "Candidate identity or metadata did not match")
    require(app.get("releaseUrl") == f"https://github.com/{case.repo}/releases/tag/{case.tag}", "Unexpected release URL")
    assets = [app.get("apk") or {}, *app.get("variants", [])]
    require(len(assets) == len(case.assets) and {a.get("name") for a in assets} == set(case.assets),
            "Exact reviewed APK set was not verified")
    for a in assets:
        name = a["name"]
        size, digest = case.assets[name]
        require(a.get("download") == case.prefix + case.tag + "/" + name
                and str(a.get("size")) == str(size) and a.get("sha256") == digest
                and verified_signers(a) == case.new_signers,
                "Unexpected APK bytes or signing certificate")
    require(row.get("sourceRef") == case.tag and re.fullmatch(r"[0-9a-f]{40}", row.get("sourceSha") or ""),
            "Missing matching release source")
    return app


def scan(case, state, public):
    check_baseline(case, state, public)
    require(command() and os.getenv("COREFETCH_VERIFY_APK_SIGNATURE") != "0", "APK signature verifier required")
    os.environ["COREFETCH_REQUIRE_APK_SIGNATURE"] = "1"
    api = bot.Github(os.getenv("GH_TOKEN", ""), 150, time.monotonic() + 10 * 60)
    repo, _ = api.get("/repos/" + case.repo)
    require(isinstance(repo, dict) and str(repo.get("id")) == case.repo_id
            and repo.get("full_name") == case.repo and repo.get("private") is False and not repo.get("archived"),
            "Upstream repository identity changed")
    # Fresh isolated row, never edit the old checkpoint during scanning.
    working = {"repos": {}}
    bot.register(working, repo)
    row = working["repos"][case.repo_id]
    stamp = int(time.time())
    bot.check_repo(api, row, 6, stamp)
    bot.refresh_publisher_badges(api, [row], max_checks=1)
    row["last"] = stamp
    validate_candidate(case, row)
    return row


def migrated(case, state, public, row):
    check_baseline(case, state, public)
    app = validate_candidate(case, row)
    raw = copy.deepcopy(app)
    bot.cm.copy_count(raw, "githubStars", row["repo"].get("githubStars"))
    topics = bot.public_topics(row["repo"].get("allTopics"))
    if topics:
        raw["topics"] = topics
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "candidate.json"
        bot.save(path, {"schemaVersion": 1, "generatedAt": now, "apps": [raw]})
        build(path, Path(tmp) / "site")
        projected = [a for a in bot.obj(Path(tmp) / "site" / "catalog.json")["apps"]
                     if a.get("package") == case.new and is_repo(case, a)]
    require(len(projected) == 1 and projected[0].get("package") == case.new, "Public projection lost candidate")
    fresh = projected[0]
    require(verified_signers(fresh.get("apk")) == case.new_signers
            and {a.get("name") for a in [fresh["apk"], *fresh.get("variants", [])]} == set(case.assets),
            "Public projection lost verified APKs")
    new_state = copy.deepcopy(state)
    new_state["repos"][case.repo_id] = copy.deepcopy(row)
    selected = new_state.setdefault("selected", {})
    selected.pop(case.old, None)
    selected[case.new] = case.repo
    new_state.setdefault("metadataChecked", {}).pop(case.repo.casefold(), None)
    new_public = {**public, "generatedAt": now, "apps": [
        fresh if a.get("package") == case.old else a for a in public["apps"]]}
    require(len(new_public["apps"]) == len(public["apps"]), "Catalog count changed")
    # Every other published row and every unrelated repository stays untouched.
    return new_state, new_public


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("scan", "apply"))
    p.add_argument("--case", required=True)
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--stage", type=Path, required=True)
    p.add_argument("--base", required=True)
    args = p.parse_args()
    case = approved_case(args.case)
    require(re.fullmatch(r"[0-9a-f]{40}", args.base), "Invalid checkpoint revision")
    state = bot.obj(args.checkpoint / "state.json")
    public = bot.obj(args.checkpoint / "public" / "catalog.json")
    if args.mode == "scan":
        row = scan(case, state, public)
        # Also verify that projection and both baseline replacements work in preview.
        migrated(case, state, public, row)
        args.stage.mkdir(parents=True, exist_ok=False)
        bot.save(args.stage / "state.json", row)
        bot.save(args.stage / "plan.json", case.plan)
        (args.stage / "base-rev").write_text(args.base + "\n")
        print("Verified approved package migration candidate; no catalog data written.")
        return
    require((args.stage / "base-rev").read_text().strip() == args.base
            and bot.obj(args.stage / "plan.json") == case.plan, "Checkpoint or migration plan changed")
    row = bot.obj(args.stage / "state.json")
    new_state, new_public = migrated(case, state, public, row)
    index = release_index(new_public)
    allowed = {r[0].casefold() for r in index["priority"] + index["regular"]}
    index["metadataChecked"] = {k: v for k, v in new_state.get("metadataChecked", {}).items()
                                if k in allowed and re.fullmatch(r"[0-9a-f]{40}", v)}
    bot.save(args.checkpoint / "state.json", new_state)
    bot.save(args.checkpoint / "public" / "catalog.json", new_public)
    bot.save(args.checkpoint / "public" / "release-watch.json", index)
    print(f"Replaced exactly one verified app; {len(public['apps']) - 1} other apps retained.")


if __name__ == "__main__":
    try:
        main()
    except MigrationRejected as exc:
        print(f"Migration rejected: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
