"""Publish a maintainer-approved public moderation snapshot, without scanning or rewriting app rows."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile

ID = re.compile(r"[A-Za-z0-9_.:#~/+\-]{1,600}\Z")

def parse_ids(raw: str) -> list[str]:
    if not raw or len(raw) > 65_000:
        raise ValueError("Provide the complete explicitly approved list as JSON.")
    ids = json.loads(raw)
    if not isinstance(ids, list) or len(ids) > 20_000:
        raise ValueError("Expected a JSON array of listing IDs.")
    if any(not isinstance(i, str) or not ID.fullmatch(i) for i in ids):
        raise ValueError("Invalid listing ID; do not include reasons or account details.")
    return sorted({i.lower() for i in ids})

def update(path: Path, ids: list[str], now: datetime | None = None) -> bool:
    before = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(before, dict) or before.get("schemaVersion") != 1 or not isinstance(before.get("apps"), list):
        raise ValueError("Refusing to modify an invalid catalog.")
    policy = {"schemaVersion": 1, "blockedAppIds": ids}
    if before.get("moderation") == policy:
        return False
    # Keep every existing catalog row and field. Only the moderation projection and
    # generation timestamp are changed so clients refresh their supplement cache.
    after = {**before, "moderation": policy,
             "generatedAt": (now or datetime.now(timezone.utc)).isoformat()}
    payload = json.dumps(after, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                      prefix=".catalog-policy-", delete=False) as tmp:
        tmp.write(payload)
        temp = Path(tmp.name)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return True

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", required=True, type=Path)
    p.add_argument("--confirm", choices=["true"], required=True)
    args = p.parse_args()
    ids = parse_ids(os.environ.get("COREFETCH_BLOCKED_IDS", ""))
    changed = update(args.catalog, ids)
    print(f"Moderation policy {'updated' if changed else 'unchanged'}: {len(ids)} blocked listing IDs.")

if __name__ == "__main__":
    main()
