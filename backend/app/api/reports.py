"""POST /reports: a PDF of one chat or project of the logged-in user (SRS FR-24)."""

import re
import threading
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, model_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import clock
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.chat import Chat
from app.models.project import Project
from app.models.user import User
from app.reports import build
from app.reports.render import ReportError, render_pdf

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportRequest(BaseModel):
    type: Literal["conversation", "project", "transparency"]
    chat_id: int | None = None
    project_id: int | None = None

    @model_validator(mode="after")
    def right_target(self):
        wanted = {"conversation": ("chat_id",), "project": ("project_id",), "transparency": ("chat_id", "project_id")}
        given = [name for name in ("chat_id", "project_id") if getattr(self, name) is not None]
        if len(given) != 1 or given[0] not in wanted[self.type]:
            raise ValueError(f"A {self.type} report needs " + " or ".join(wanted[self.type]))
        return self


# Kept in this process: enough for one server, and it resets on a restart.
_recent: dict[int, deque] = defaultdict(deque)
_lock = threading.Lock()


def check_rate(user_id: int, per_hour: int) -> None:
    now = time.monotonic()
    with _lock:
        used = _recent[user_id]
        while used and now - used[0] > 3600:
            used.popleft()
        if len(used) >= per_hour:
            raise HTTPException(status_code=429, detail="Too many reports. Try again later.")
        used.append(now)


@router.post("", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def make_report(
    body: ReportRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    chat = item = None
    if body.chat_id is not None:
        chat = db.get(Chat, body.chat_id)
        if chat is None or chat.user_id != user.user_id:
            raise HTTPException(status_code=404, detail="Chat not found")
    else:
        item = db.get(Project, body.project_id)
        if item is None or item.user_id != user.user_id:
            raise HTTPException(status_code=404, detail="Project not found")
    check_rate(user.user_id, settings.reports_per_hour)
    job = None
    try:
        if body.type == "conversation":
            report, job = build.conversation(db, chat)
        elif body.type == "project":
            report, job = build.project(db, item)
        else:
            report = build.transparency(db, user, settings, chat=chat, item=item)
    except build.NoData:
        raise HTTPException(status_code=409, detail="There is no data to report yet.") from None
    if job is not None and job.text.strip():
        build.add_summary(db, report, job, settings)
    today = clock.now()
    try:
        pdf = render_pdf(
            {"title": report.title, "user": user.name, "date": today.strftime("%d %b %Y"),
             "sections": report.sections, "notes": report.notes},
            settings,
        )
    except ReportError as error:
        raise HTTPException(status_code=503 if error.kind == "node_missing" else 502, detail=error.message) from None
    name = re.sub(r"[^a-z]+", "-", body.type) + f"-report-{today:%Y-%m-%d}.pdf"
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})
