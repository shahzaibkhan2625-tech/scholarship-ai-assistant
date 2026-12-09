"""Scholarship read schema (002 US5, FR-LIFECYCLE-1, contracts `ScholarshipLifecycleView`).

Deliberately minimal: it exists so a record's single lifecycle state is observable
over HTTP. Both state fields are the enums themselves, so a response can only ever
carry one value from the fixed set."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.scholarship import LifecycleStatus, VerificationStatus


class OfficialPage(BaseModel):
    """006: one page of the record's official page set, as the last confirmation run left it."""

    model_config = ConfigDict(from_attributes=True)

    url: str
    role: str  # intro | eligibility | apply | funding | documents | other
    fetched_at: datetime | None = None
    outcome: str  # fetched | fetch_failed | robots_blocked | skipped_cap | skipped_size | not_included


class ScholarshipLifecycleView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    lifecycle_status: LifecycleStatus
    verification_status: VerificationStatus
    last_verified_at: datetime | None = None
    deadline: date | None = None
    # 004 (contracts/api-delta.md section 2): all optional with defaults, filled by the confirmation step and the
    # country storage in later batches, so a client written against 003 keeps parsing.
    deadline_state: str = "unknown"  # date | rolling | not_applicable | unknown
    official_page_url: str | None = None
    confirmed_at: datetime | None = None
    evidence: list[dict[str, Any]] = []
    countries: list[str] = []
    country_groups: list[str] = []
    country_raw: str | None = None
    # 006 (contracts/api-delta.md): additive. Empty for a record with no page set. Each `evidence` item also carries
    # `evidence_url`, the page its quote was found on (null for facts stored before 006).
    official_pages: list[OfficialPage] = []
