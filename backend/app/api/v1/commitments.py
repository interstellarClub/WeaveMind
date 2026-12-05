from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import CurrentUser, DatabaseSession
from app.core.errors import AppError
from app.repositories.sql.models import Commitment
from app.schemas.commitment import (
    CommitmentCreate,
    CommitmentResponse,
    CommitmentRevisitRequest,
    CommitmentUpdate,
)

router = APIRouter(prefix="/commitments", tags=["commitments"])


@router.get("", response_model=list[CommitmentResponse])
async def list_commitments(
    db: DatabaseSession,
    user: CurrentUser,
) -> list[CommitmentResponse]:
    rows = (
        await db.scalars(
            select(Commitment)
            .where(Commitment.user_id == user.id)
            .order_by(Commitment.created_at.desc())
        )
    ).all()
    return [CommitmentResponse.model_validate(row, from_attributes=True) for row in rows]


@router.post("", response_model=CommitmentResponse, status_code=201)
async def create_commitment(
    payload: CommitmentCreate,
    db: DatabaseSession,
    user: CurrentUser,
) -> CommitmentResponse:
    commitment = Commitment(
        user_id=user.id,
        task_id=payload.task_id,
        description=payload.description,
        due_at=payload.due_at,
    )
    db.add(commitment)
    await db.commit()
    await db.refresh(commitment)
    return CommitmentResponse.model_validate(commitment, from_attributes=True)


@router.patch("/{commitment_id}", response_model=CommitmentResponse)
async def update_commitment(
    commitment_id: str,
    payload: CommitmentUpdate,
    db: DatabaseSession,
    user: CurrentUser,
) -> CommitmentResponse:
    commitment = await db.scalar(
        select(Commitment).where(
            Commitment.id == commitment_id,
            Commitment.user_id == user.id,
        )
    )
    if commitment is None:
        raise AppError(404, "commitment_not_found", "行动承诺不存在")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(commitment, field, value)
    commitment.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(commitment)
    return CommitmentResponse.model_validate(commitment, from_attributes=True)


@router.get("/due", response_model=list[CommitmentResponse])
async def due_commitments(
    db: DatabaseSession,
    user: CurrentUser,
    within_hours: int = Query(default=24, ge=1, le=720),
) -> list[CommitmentResponse]:
    cutoff = datetime.now(UTC) + timedelta(hours=within_hours)
    rows = (
        await db.scalars(
            select(Commitment)
            .where(
                Commitment.user_id == user.id,
                Commitment.status.in_(["open", "in_progress"]),
                Commitment.due_at.is_not(None),
                Commitment.due_at <= cutoff,
            )
            .order_by(Commitment.due_at)
        )
    ).all()
    return [CommitmentResponse.model_validate(row, from_attributes=True) for row in rows]


@router.post("/{commitment_id}/revisit", response_model=CommitmentResponse)
async def revisit_commitment(
    commitment_id: str,
    payload: CommitmentRevisitRequest,
    db: DatabaseSession,
    user: CurrentUser,
) -> CommitmentResponse:
    commitment = await db.scalar(
        select(Commitment).where(
            Commitment.id == commitment_id,
            Commitment.user_id == user.id,
        )
    )
    if commitment is None:
        raise AppError(404, "commitment_not_found", "行动承诺不存在")
    now = datetime.now(UTC)
    commitment.status = payload.status
    commitment.last_revisit_at = now
    commitment.last_revisit_note = payload.note
    commitment.revisit_count += 1
    commitment.updated_at = now
    await db.commit()
    await db.refresh(commitment)
    return CommitmentResponse.model_validate(commitment, from_attributes=True)
