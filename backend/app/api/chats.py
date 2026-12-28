"""/chats: create, list, open, rename, delete, search, and send a message (SRS FR-3, FR-4).

Every endpoint needs a login (get_current_user) and only sees the user's own chats (BR-1).
"""

from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.orm import Session

from app.agents import service as agent_service
from app.agents.stream import stream_task
from app.api.deps import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db, get_session_factory
from app.models.project import Project
from app.models.user import User
from app.schemas.chat import ChatCreate, ChatDetail, ChatOut, ChatUpdate, ProjectRef, SendMessage
from app.services import chat_service, document_service
from app.services.chat_service import ChatError, Turn
from app.services.chat_stream import SessionFactory, stream_reply
from app.services.event_pump import pump
from app.websearch import service as web_service

router = APIRouter(prefix="/chats", tags=["chats"])

STATUS_FOR_KIND = {"not_found": 404, "empty_message": 422, "nothing_to_do": 409}


def http_error(error: ChatError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR_KIND[error.kind], detail=error.message)


@router.post("", response_model=ChatOut, status_code=201)
def create_chat(
    body: ChatCreate | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Start a new, empty chat."""
    return chat_service.create_chat(db, user.user_id, body.title if body else None)


@router.get("", response_model=list[ChatOut])
def list_chats(
    q: str | None = Query(default=None, max_length=200, description="Only chats whose title or messages contain this text"),
    scope: Literal["personal", "all"] = Query(
        default="personal", description="personal = chats outside projects (the sidebar), all = also project chats"
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """My chats, the most recently active first. Add ?q=... to search titles and message text.
    Chats that belong to a project are listed inside the project (GET /projects/{id}/chats)."""
    return chat_service.list_chats(db, user.user_id, q, include_projects=scope == "all")


@router.get("/{chat_id}", response_model=ChatDetail)
def open_chat(chat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """One chat with all its messages (each reply carries its routing note)."""
    try:
        chat = chat_service.own_chat(db, user.user_id, chat_id)
    except ChatError as error:
        raise http_error(error) from None
    project = db.get(Project, chat.project_id) if chat.project_id is not None else None
    return ChatDetail(
        chat_id=chat.chat_id,
        project_id=chat.project_id,
        project=ProjectRef(project_id=project.project_id, title=project.title) if project else None,
        title=chat.title,
        pinned=chat.pinned,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
        messages=chat_service.chat_messages(db, chat.chat_id),
    )


@router.patch("/{chat_id}", response_model=ChatOut)
def update_chat(
    chat_id: int,
    body: ChatUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return chat_service.update_chat(db, user.user_id, chat_id, body.title, body.pinned)
    except ChatError as error:
        raise http_error(error) from None


@router.delete("/{chat_id}", status_code=204)
def delete_chat(chat_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        chat_service.delete_chat(db, user.user_id, chat_id)
    except ChatError as error:
        raise http_error(error) from None
    return Response(status_code=204)


def get_turn(
    chat_id: int,
    body: SendMessage,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Turn:
    """Runs BEFORE the stream starts, so a wrong chat id or an empty message is a normal
    404 or 422 and not a broken stream. It also saves the user's message."""
    try:
        chat = chat_service.own_chat(db, user.user_id, chat_id)
        if body.task_mode and agent_service.used_today(db, user.user_id) >= settings.agent_max_tasks_per_day:
            raise HTTPException(
                status_code=429,
                detail=f"You have used all {settings.agent_max_tasks_per_day} tasks of today. Send it as a normal message.",
            )
        turn = chat_service.prepare_turn(
            db, user.user_id, chat, body.action, body.text, body.use_knowledge or body.scope is not None, settings
        )
        turn = replace(turn, task_mode=body.task_mode, use_web=body.web and web_service.available(settings))
        scope = body.scope
        if scope is not None and scope.mode == "project":
            if chat.project_id is None:
                raise HTTPException(status_code=422, detail="This chat is not part of a project.")
            # the browser's default for project chats: with nothing to read yet, just answer normally
            if not document_service.has_indexed_documents(db, chat.project_id):
                return replace(turn, use_knowledge=False)
        # a project chat reads its project's documents unless something else was chosen
        if turn.use_knowledge and chat.project_id is not None and (scope is None or scope.mode == "project"):
            return replace(turn, documents_of_project=chat.project_id)
        if scope is None or scope.mode in ("all", "project"):
            return turn
        if scope.mode == "collection":
            return replace(turn, collection_id=scope.collection_id)
        return replace(turn, document_ids=tuple(scope.document_ids))
    except ChatError as error:
        raise http_error(error) from None


@router.post("/{chat_id}/messages", response_class=EventSourceResponse)
async def send_message(
    turn: Turn = Depends(get_turn),
    settings: Settings = Depends(get_settings),
    session_factory: SessionFactory = Depends(get_session_factory),
) -> AsyncIterator[ServerSentEvent]:
    """Send a message and receive the reply as a stream of Server-Sent Events:
    start, fallback, token (many), done, or error; with use_knowledge also the retrieval events
    and sources. See services/chat_stream.py. With task_mode the multi-agent events (plan, step_start,
    step_done, retry, partial) are sent too, see agents/stream.py.

    The stream is a blocking generator. `pump` runs it in a thread and saves a half written reply
    when the browser disconnects (Stop generating), see services/event_pump.py."""
    answer = stream_task if turn.task_mode else stream_reply
    async for event in pump(answer(turn, settings, session_factory)):
        yield event
