"""Web search results and project plans, as sent to and from the browser."""

from pydantic import BaseModel, Field

from app.schemas.project import TaskDescription, Title


class WebResultOut(BaseModel):
    number: int  # the [n] in the answer
    title: str
    url: str
    domain: str


class WebOut(BaseModel):
    queries: list[str]  # exactly what was sent to the search service
    results: list[WebResultOut]
    searches: int
    note: str | None = None


class PlanTask(BaseModel):
    title: Title
    description: TaskDescription = ""


class PlanOut(BaseModel):
    """The project offered under a plan answer. project_id is set once it was created."""

    project_name: str
    tasks: list[PlanTask]
    project_id: int | None = None


class ProjectFromPlan(BaseModel):
    """What the user confirmed in the dialog."""

    name: Title
    tasks: list[PlanTask] = Field(min_length=1, max_length=10)
    move_chat: bool = True  # make the chat of the plan a chat of the new project


class WebSettingsOut(BaseModel):
    available: bool  # a key is set and web search is switched on
    used_today: int
    max_per_day: int
