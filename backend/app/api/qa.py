import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.research_qa.agent import answer_question
from app.api.llm_responses import LLM_UNAVAILABLE_RESPONSES
from app.api.deps import get_current_user
from app.data.repositories import scholarship_repo
from app.data.repositories.db import get_db
from app.models.user import User
from app.schemas.qa import QaAnswer

router = APIRouter()


class QaRequest(BaseModel):
    question: str


@router.post("/{scholarship_id}/qa", response_model=QaAnswer, responses={**LLM_UNAVAILABLE_RESPONSES})
def ask_question(
    scholarship_id: uuid.UUID,
    payload: QaRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QaAnswer:
    # 004: the answer carries the record's status and is never labelled Verified for a record that is not `verified`
    record = scholarship_repo.get_by_id(db, scholarship_id)
    record_status = record.verification_status.value if record is not None else None
    return answer_question(payload.question, str(scholarship_id), record_status=record_status)
