"""/memories and /settings/memory: what Synoras remembers about me (FR-5 to FR-10).

Every endpoint needs a login and only sees the user's own memories (BR-1, BR-14). A memory,
version or conflict of somebody else is answered 404, like one that does not exist.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.clock import get_now
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.memory import profile, store
from app.memory.store import MemoryProblem
from app.models.memory import Memory, MemoryConflict
from app.models.user import User
from app.rag.embeddings import EmbeddingError
from app.schemas.memory import (
    BulkAction,
    CategoryCount,
    ConflictOut,
    DeleteAll,
    MemoryActivity,
    MemoryCreate,
    MemoryOut,
    MemorySetting,
    MemorySettingUpdate,
    MemorySummary,
    MemoryUpdate,
    NewConflict,
    ResolveBody,
    SavedMemory,
    SummaryText,
    VersionOut,
)

router = APIRouter(prefix="/memories", tags=["memory"])
settings_router = APIRouter(prefix="/settings", tags=["memory"])

STATUS_FOR_KIND = {"not_found": 404, "invalid": 422, "secret": 422, "conflict": 409, "full": 409}


def problem(error: MemoryProblem | EmbeddingError) -> HTTPException:
    if isinstance(error, EmbeddingError):
        return HTTPException(status_code=503, detail=str(error))
    return HTTPException(status_code=STATUS_FOR_KIND[error.kind], detail=error.message)


def to_out(memory: Memory, settings: Settings, now: datetime) -> MemoryOut:
    return MemoryOut(
        memory_id=memory.memory_id, text=memory.text, type=memory.type, category=memory.category,
        status=memory.status,
        confidence=round(store.effective_confidence(memory, settings, now), 4),
        days_until_check=(None if memory.status == "archived" else round(store.check_in_days(memory, settings, now) or 0.0, 1)),
        last_confirmed_at=memory.last_confirmed_at, created_at=memory.created_at, updated_at=memory.updated_at,
        source_chat_id=memory.source_chat_id, source_message_id=memory.source_message_id,
    )


def conflict_out(conflict: MemoryConflict, existing_text: str) -> ConflictOut:
    return ConflictOut(
        conflict_id=conflict.conflict_id, existing_memory_id=conflict.existing_memory_id, existing_text=existing_text,
        new_text=conflict.new_text, new_type=conflict.new_type, new_category=conflict.new_category,
        status=conflict.status, resolution=conflict.resolution, created_at=conflict.created_at,
        resolved_at=conflict.resolved_at,
    )


# Fixed paths first: "/memories/conflicts" must not be read as a memory id.


@router.get("", response_model=list[MemoryOut])
def list_memories(
    status: Literal["active", "needs_check", "archived"] | None = None,
    type: Literal["stable", "slow", "fast"] | None = None,
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=50),
    sort: Literal["newest", "oldest", "attention"] | None = None,
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """My memories with their confidence and the days left before a check. Without `sort`: newest
    change first. Without `limit`: all of them."""
    found = store.list_memories(db, user.user_id, settings, now, status, type, search, category, sort, limit, offset)
    return [to_out(m, settings, now) for m in found]


@router.post("", response_model=MemoryOut, status_code=201)
def add_memory(
    body: MemoryCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    try:
        memory = store.add_by_hand(db, user.user_id, body.text, body.type, body.category, settings, now)
    except (MemoryProblem, EmbeddingError) as error:
        raise problem(error) from None
    profile.request(db, user.user_id, settings, now)
    return to_out(memory, settings, now)


@router.delete("", status_code=200)
def delete_all(
    body: DeleteAll,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete every memory I have. The body must be {"confirm": true}."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail='Send {"confirm": true} to delete all memories.')
    return {"deleted": store.delete_all(db, user.user_id)}


@router.get("/categories", response_model=list[CategoryCount])
def list_categories(
    status: Literal["active", "needs_check", "archived"] | None = None,
    type: Literal["stable", "slow", "fast"] | None = None,
    search: str | None = Query(default=None, max_length=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """My categories and how many memories each has, under the same filters as the list."""
    found = store.categories(db, user.user_id, settings, now, status, type, search)
    return [CategoryCount(category=name, count=count) for name, count in found]


@router.post("/bulk")
def bulk_action(
    body: BulkAction,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """Archive or delete the chosen memories in one call."""
    done = store.bulk(db, user.user_id, body.ids, body.action, now)
    profile.request(db, user.user_id, settings, now)
    return {"done": done}


@router.get("/summary-text", response_model=SummaryText)
def summary_text(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """The paragraph about me, written from my active memories (decisions A70)."""
    return profile.view(db, user.user_id, settings, now)


@router.post("/summary-text/refresh", response_model=SummaryText)
def refresh_summary_text(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """Write it again now. Nothing happens when no memory changed."""
    profile.request(db, user.user_id, settings, now, force=True)
    return profile.view(db, user.user_id, settings, now)


@router.get("/conflicts", response_model=list[ConflictOut])
def list_conflicts(
    status: Literal["pending", "resolved"] = "pending",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [conflict_out(c, m.text) for c, m in store.pending_conflicts(db, user.user_id, status)]


@router.post("/conflicts/{conflict_id}/resolve", response_model=ConflictOut)
def resolve_conflict(
    conflict_id: int,
    body: ResolveBody,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    try:
        conflict = store.resolve_conflict(db, user.user_id, conflict_id, body.resolution, settings, now)
        memory = store.own_memory(db, user.user_id, conflict.existing_memory_id)
    except (MemoryProblem, EmbeddingError) as error:
        raise problem(error) from None
    profile.request(db, user.user_id, settings, now)
    return conflict_out(conflict, memory.text)


@router.get("/summary", response_model=MemorySummary)
def summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """The numbers for the page header and the sidebar badge, in one call."""
    return store.summary(db, user.user_id, settings, now)


@router.get("/activity", response_model=MemoryActivity)
def activity(
    chat_id: int,
    message_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """What the background job made from one user message of mine. Nothing (empty lists) when it is
    not finished, when nothing was kept, or when the chat or message is not mine."""
    saved, conflicts = store.activity(db, user.user_id, chat_id, message_id)
    return MemoryActivity(
        saved=[SavedMemory(memory_id=m.memory_id, text=m.text) for m in saved],
        conflicts=[
            NewConflict(conflict_id=c.conflict_id, existing_memory_id=c.existing_memory_id, new_text=c.new_text) for c in conflicts
        ],
    )


@router.get("/recheck", response_model=list[MemoryOut])
def recheck(
    chat_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """Memories to ask "is this still true?" about in this chat. At most 2 different ones per chat
    (a reload gives the same ones back while they are unanswered)."""
    try:
        found = store.recheck(db, user.user_id, chat_id, settings, now)
    except MemoryProblem as error:
        raise problem(error) from None
    return [to_out(m, settings, now) for m in found]


@router.get("/{memory_id}", response_model=MemoryOut)
def get_memory(
    memory_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """One memory of mine (the chat links to a single one)."""
    store.sweep(db, settings, now, user.user_id)
    try:
        memory = store.own_memory(db, user.user_id, memory_id)
    except MemoryProblem as error:
        raise problem(error) from None
    return to_out(memory, settings, now)


@router.patch("/{memory_id}", response_model=MemoryOut)
def update_memory(
    memory_id: int,
    body: MemoryUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """Edit the text, type or category (the old text stays in the history and the memory counts
    as confirmed), or archive / un-archive it with status."""
    try:
        memory = store.edit(db, user.user_id, memory_id, settings, now, body.text, body.type, body.category, body.status)
    except (MemoryProblem, EmbeddingError) as error:
        raise problem(error) from None
    profile.request(db, user.user_id, settings, now)
    return to_out(memory, settings, now)


@router.post("/{memory_id}/confirm", response_model=MemoryOut)
def confirm_memory(
    memory_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    """"Yes, this is still true": confidence goes back to 100%."""
    try:
        memory = store.confirm_by_user(db, user.user_id, memory_id, now)
    except MemoryProblem as error:
        raise problem(error) from None
    profile.request(db, user.user_id, settings, now)
    return to_out(memory, settings, now)


@router.delete("/{memory_id}", status_code=204)
def delete_memory(
    memory_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    try:
        store.delete_memory(db, user.user_id, memory_id)
    except MemoryProblem as error:
        raise problem(error) from None
    profile.request(db, user.user_id, settings, now)
    return Response(status_code=204)


@router.get("/{memory_id}/versions", response_model=list[VersionOut])
def memory_versions(memory_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return store.versions(db, user.user_id, memory_id)
    except MemoryProblem as error:
        raise problem(error) from None


@router.post("/{memory_id}/restore/{version_id}", response_model=MemoryOut)
def restore_version(
    memory_id: int,
    version_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
):
    try:
        memory = store.restore(db, user.user_id, memory_id, version_id, settings, now)
    except (MemoryProblem, EmbeddingError) as error:
        raise problem(error) from None
    profile.request(db, user.user_id, settings, now)
    return to_out(memory, settings, now)


@settings_router.get("/memory", response_model=MemorySetting)
def get_memory_setting(user: User = Depends(get_current_user)):
    return MemorySetting(memory_enabled=user.auto_memory)


@settings_router.patch("/memory", response_model=MemorySetting)
def set_memory_setting(body: MemorySettingUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Switch memory on or off. Off: nothing new is collected and nothing is added to answers;
    the memories already saved stay and can still be read, edited and deleted."""
    user.auto_memory = body.enabled
    db.commit()
    return MemorySetting(memory_enabled=user.auto_memory)
