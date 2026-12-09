"""Scholarship lifecycle read route (002 US5, FR-LIFECYCLE-1, contracts `/scholarships/{scholarship_id}`).

Bearer auth like `/sources/health` and `/coverage` (no operator gate yet). Read-only:
the only way a record's lifecycle changes is a monitoring/ingestion outcome."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.data.repositories import record_page_repo, scholarship_repo
from app.data.repositories.db import get_db
from app.models.record_confirmation import RecordConfirmation
from app.models.user import User
from app.schemas.scholarship import OfficialPage, ScholarshipLifecycleView

router = APIRouter()


@router.get(
    "/scholarships/{scholarship_id}",
    response_model=ScholarshipLifecycleView,
    responses={404: {"description": "scholarship_id not found"}},
)
def get_scholarship(
    scholarship_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScholarshipLifecycleView:
    scholarship = scholarship_repo.get_by_id(db, scholarship_id)
    if scholarship is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scholarship not found")
    view = ScholarshipLifecycleView.model_validate(scholarship)
    # 004 (contracts/api-delta.md section 2): the deadline state, the record's own page and the grounded evidence.
    confirmation = db.get(RecordConfirmation, scholarship.id)
    return view.model_copy(
        update={
            "deadline_state": scholarship_repo.deadline_state(db, scholarship),
            "official_page_url": confirmation.official_page_url if confirmation is not None else None,
            "confirmed_at": confirmation.confirmed_at if confirmation is not None else None,
            "evidence": scholarship_repo.evidence_entries(db, scholarship),
            "official_pages": [OfficialPage.model_validate(p) for p in record_page_repo.list_for(db, scholarship.id)],
            **scholarship_repo.country_view(db, scholarship),
        }
    )
