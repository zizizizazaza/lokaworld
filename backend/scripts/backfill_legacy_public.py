#!/usr/bin/env python3
"""Let already-delivered completion emails open without a sign-in.

Completion emails sent before the share-token change link to
`/#studio?project=<id>`, which demands a Privy sign-in — and that sign-in
cannot finish inside a mail client's in-app browser, because the PKCE
verifier lives in sessionStorage and does not survive the hand-off to the
system browser. The callback throws, the app re-opens the login modal, and
on a phone that reads as "I clicked the link, logged in, and there is still
no report".

Those messages are already in people's inboxes and cannot be edited. So for
that one closed set of projects, this marks `legacy_public` — the id alone
then authorises a read-only view (see project.py's /legacy-token).

THE CUTOFF MATTERS. Every project notified from here on carries a real
share token in its email and must not be flagged, so the default cutoff is
the moment this script starts. Run it once after deploying; running it again
later is harmless (it re-uses the same cutoff semantics and skips anything
already flagged), but passing a cutoff in the future would widen access to
projects that never needed it.

    python backend/scripts/backfill_legacy_public.py --dry-run
    python backend/scripts/backfill_legacy_public.py
    python backend/scripts/backfill_legacy_public.py --revoke   # undo, all of it
"""
from __future__ import annotations

import argparse
import secrets
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import session_scope, init_db          # noqa: E402
from app.models_db import Project                  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true",
                    help="list what would change, write nothing")
    ap.add_argument("--before", default=None,
                    help="ISO timestamp; only projects notified before this "
                         "are flagged (default: now)")
    ap.add_argument("--revoke", action="store_true",
                    help="clear legacy_public on EVERY project — the kill "
                         "switch for this whole mechanism")
    args = ap.parse_args()

    init_db()

    if args.revoke:
        with session_scope() as s:
            rows = s.query(Project).filter(Project.legacy_public.is_(True)).all()
            print(f"clearing legacy_public on {len(rows)} project(s)")
            if not args.dry_run:
                for p in rows:
                    p.legacy_public = False
        print("done" if not args.dry_run else "dry run — nothing written")
        return 0

    cutoff = datetime.fromisoformat(args.before) if args.before else datetime.utcnow()
    print(f"cutoff: {cutoff.isoformat()} (projects notified before this)")

    with session_scope() as s:
        rows = (s.query(Project)
                .filter(Project.notified_at.is_not(None),
                        Project.notified_at < cutoff,
                        Project.status == "completed",
                        Project.legacy_public.is_(False))
                .all())
        print(f"{len(rows)} project(s) to flag")
        minted = 0
        for p in rows:
            # A flagged project with no token is unreadable — /legacy-token
            # refuses to mint on an unauthenticated request, by design.
            if not p.share_token:
                p.share_token = secrets.token_urlsafe(32)
                minted += 1
            print(f"  {p.id}  {(p.title or p.scenario or '')[:52]}")
            if not args.dry_run:
                p.legacy_public = True
        if args.dry_run:
            s.rollback()
            print("dry run — nothing written")
        else:
            print(f"flagged {len(rows)}, minted {minted} missing token(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
