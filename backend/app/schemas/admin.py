"""The shape of the data of the /admin endpoints: account fields, counts and system facts only."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AdminUser(BaseModel):
    user_id: int
    name: str
    email: str
    role: str
    status: str
    created_at: datetime
    last_login_at: datetime | None
    chats: int
    documents: int
    memories: int
    projects: int


class UserPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AdminUser]


class UserStatus(BaseModel):
    user_id: int
    status: str


class ResetLink(BaseModel):
    link: str  # shown once: only its hash is stored
    expires_at: datetime
    emailed: bool
    email_problem: str | None


class ActionOut(BaseModel):
    action_id: int
    admin: str
    target: str
    action: str
    created_at: datetime


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: int
    task_name: str
    status: str
    started_at: datetime
    seconds: float | None
    error: str | None


class ErrorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: int
    source: str
    location: str
    message: str
    created_at: datetime


class SystemStatus(BaseModel):
    worker_online: bool
    queue_length: int | None
    database: bool
    redis: bool
    ollama: bool
    ollama_models: list[str]
    groq_configured: bool  # only yes or no, never a key
    openrouter_configured: bool
    tavily_configured: bool
    disk_free_bytes: int | None
    disk_total_bytes: int | None
    users_total: int
    calls_today: int
    cost_today: float
    job_counts: dict[str, int]
    jobs: list[JobOut]
    errors: list[ErrorOut]
