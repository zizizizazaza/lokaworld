"""
Database models — User and Project.

Naming note: the existing `models/` package holds **pydantic** models (DTO
schemas for the workflow DAG, decision points, etc). To avoid clashing with
those, this file lives at `app/models_db.py`. Future ORM models go here too.

Columns we care about on Project:
  id            UUID-shaped string, matches the existing project_id format
                (filename in uploads/projects/<project_id>/). Keeping the
                same id means we don't need to migrate the file system.
  owner_id      FK → users.id. NULL means "anonymous / pre-account-system"
                (we keep these readable by anyone for back-compat during
                migration; new endpoints will require non-NULL).
  scenario      The user's scenario text (truncated 500 chars). Stored so
                the dashboard can show it without reading project.json.
  status        running | completed | failed
  run_id        Latest workflow run for this project (null until kickoff)
  created_at    when /api/project or workflow/run was first called
  finished_at   when status flipped to completed/failed
  meta          opaque JSON, room for future fields without migration
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    JSON, Boolean, Column, DateTime, ForeignKey, Index, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class User(Base):
    __tablename__ = "users"

    # Privy DID (e.g. "did:privy:cm...") — we use that as the primary key
    # so we don't need our own user uuid column. Length 200 is generous.
    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    email: Mapped[Optional[str]] = mapped_column(String(320), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # `meta` holds whatever else Privy gives us (linked accounts, wallet
    # addresses, etc) without needing a schema migration each time.
    meta: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    projects = relationship("Project", back_populates="owner", lazy="selectin")

    def __repr__(self) -> str:
        return f"<User {self.id[:24]}... email={self.email}>"


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_id: Mapped[Optional[str]] = mapped_column(
        String(200), ForeignKey("users.id"), nullable=True, index=True,
    )
    scenario: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    meta: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    # Read-only public share token. Null = not shared. Owner mints via
    # POST /api/project/<id>/share, can revoke (set null) any time.
    # GET /api/share/<token> resolves back to the project's bundle.
    share_token: Mapped[Optional[str]] = mapped_column(
        String(64), unique=True, nullable=True, index=True,
    )
    # When we sent the completion email (UTC). Null = never sent. Guards
    # against duplicate sends if the worker retries the post-run hook.
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # Readable by anyone holding the project id, with no account.
    #
    # Set ONLY on projects whose completion email went out before the email
    # carried a share token — those messages link to /#studio?project=<id>,
    # which demands a sign-in that cannot complete inside a mail client's
    # in-app browser (the PKCE verifier lives in sessionStorage and does not
    # survive the hand-off to the system browser). Those emails are already
    # delivered and cannot be edited, so the only way their links open is to
    # let the id alone authorise the read.
    #
    # Deliberately NOT the default for new projects: they get a real
    # 256-bit share token in the email instead. This flag exists to close
    # out one fixed, historical set, and it is a switch — flip it off per
    # project or across the table and the old links stop working again.
    legacy_public: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false")

    owner = relationship("User", back_populates="projects")

    # Composite index for dashboard queries: user's projects sorted by
    # creation time. Index on (owner_id, created_at DESC).
    __table_args__ = (
        Index("ix_projects_owner_created", "owner_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Project {self.id} owner={self.owner_id} status={self.status}>"


class InviteCode(Base):
    """A single-use invite code, redeemed once and then bound to the user
    who redeemed it.

    Semantics (vs. the legacy shared-passphrase env list): a code is
    consumed on first redemption — `redeemed_by` flips from NULL to the
    Privy DID and can never be reused by anyone else. Approval then lives
    on the USER (users.meta.invite_redeemed), so it survives device /
    browser changes: the gate checks the user, not a per-request header.
    """

    __tablename__ = "invite_codes"

    # The code itself is the primary key — stored lowercased so lookups
    # are case-insensitive without a functional index.
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    # NULL = unredeemed. Once set, this code is spent.
    redeemed_by: Mapped[Optional[str]] = mapped_column(
        String(200), ForeignKey("users.id"), nullable=True, index=True,
    )
    redeemed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False,
    )
    # Optional human note ("beta wave 1", a person's name, …).
    note: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    def __repr__(self) -> str:
        state = f"redeemed_by={self.redeemed_by[:16]}…" if self.redeemed_by else "unredeemed"
        return f"<InviteCode {self.code} {state}>"
