from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_owned_or_404, paginate
from app.core.database import get_db
from app.models import Note, User
from app.schemas import NoteCreate, NoteRead, NoteUpdate, PaginatedResponse

router = APIRouter(prefix="/api/v1/notes", tags=["notes"])


@router.post("", response_model=NoteRead, status_code=status.HTTP_201_CREATED)
async def create_note(
    payload: NoteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Note:
    note = Note(**payload.model_dump(), user_id=current_user.id)
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return note


@router.get("", response_model=PaginatedResponse[NoteRead])
async def list_notes(
    is_pinned: bool | None = None,
    search: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[NoteRead]:
    stmt = (
        select(Note)
        .where(Note.user_id == current_user.id)
        .order_by(Note.is_pinned.desc(), Note.created_at.desc())
    )
    if is_pinned is not None:
        stmt = stmt.where(Note.is_pinned == is_pinned)
    if search is not None:
        stmt = stmt.where(Note.title.ilike(f"%{search}%"))

    items, total = await paginate(db, stmt, limit, offset)
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{note_id}", response_model=NoteRead)
async def get_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Note:
    return await get_owned_or_404(db, Note, note_id, current_user.id)


@router.patch("/{note_id}", response_model=NoteRead)
async def update_note(
    note_id: UUID,
    payload: NoteUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Note:
    note = await get_owned_or_404(db, Note, note_id, current_user.id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(note, field, value)
    await db.commit()
    await db.refresh(note)
    return note


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    note_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    note = await get_owned_or_404(db, Note, note_id, current_user.id)
    await db.delete(note)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
