"""Settings for the whole backend, read from backend/.env (SI-4: keys stay on the server)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> parents[2] is the backend/ folder.
# Building the path from this file means it works no matter where you run the command.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",  # unknown lines in .env are skipped, not errors
    )

    # Cloud model keys. Empty by default so the app starts without a .env file.
    groq_api_key: SecretStr = SecretStr("")
    openrouter_api_key: SecretStr = SecretStr("")

    # Which model runs each tier (see decisions A10). Names live in .env so they can
    # be changed without touching code: free models on OpenRouter come and go.
    groq_model: str = ""  # smaller cloud tier (Medium)
    openrouter_model: str = ""  # stronger cloud tier (High)
    ollama_model: str = ""  # local tier (Low); empty until Ollama is installed
    ollama_base_url: str = "http://127.0.0.1:11434"
    # A small PC loads and runs a local model slowly, so it gets longer than the cloud models.
    ollama_timeout_seconds: int = 120
    # On: every local reply prints one timing line in the server terminal (no message text).
    ollama_debug_timing: bool = False

    # Documents (knowledge base). Uploaded files are kept on disk in upload_dir; the database
    # keeps only their path.
    upload_dir: Path = ENV_FILE.parent / "uploads"
    max_upload_mb: int = 20  # FR-14
    max_documents_per_user: int = 200
    max_documents_per_collection: int = 50  # "Unsorted" has no limit of its own
    chunk_size: int = 1000  # characters in one piece of a document
    chunk_overlap: int = 150  # characters two neighbouring pieces share
    # Embeddings come from a local Ollama model (decisions A20). Use the SAME model on every PC.
    # The database column holds exactly 768 numbers: another size needs a new migration.
    embedding_model: str = "nomic-embed-text"
    embedding_dimensions: int = 768
    embedding_batch_size: int = 16

    # Knowledge graph extraction. NOTE: with groq or openrouter the document TEXT is sent to them.
    # "router" rates every chunk and picks the tier per chunk (FR-27).
    extraction_provider: Literal["groq", "openrouter", "ollama", "router"] = "groq"
    extraction_batch_size: int = 3  # chunks sent in one call
    extraction_max_tokens: int = 4000  # room for the answer
    extraction_max_retries: int = 3  # waits on a rate limit before pausing
    extraction_retry_seconds: float = 5.0  # first wait; it doubles each time
    extraction_pause_seconds: int = 120  # after a pause, try again this much later
    extraction_max_pauses: int = 10
    # Knowledge base answers in chat (graph retrieval).
    retrieval_seed_entities: int = 5  # entities closest to the question
    retrieval_hops: int = 2  # how far relations are followed
    retrieval_max_entities: int = 50
    retrieval_vector_chunks: int = 3  # closest chunks that are always included
    retrieval_max_chunks: int = 6  # all chunks given to the model (free plans are small)

    # Memory (decisions A47 to A55). Decay is per day: confidence = exp(-rate * days since the user
    # last confirmed the memory). A memory below the threshold needs a check and is not used.
    memory_decay_stable: float = 0.001  # half-life about 693 days
    memory_decay_slow: float = 0.005  # about 139 days
    memory_decay_fast: float = 0.03  # about 23 days
    memory_threshold: float = 0.5
    memory_recheck_per_chat: int = 2  # "is this still true?" questions in one chat
    memory_restate_similarity: float = 0.90  # at least this similar = the user said it again
    memory_conflict_similarity: float = 0.75  # from here up, a model judges "same / contradicts / unrelated"
    # Same category and at least this similar (but below the line above): a model judges too (A56).
    memory_same_category_similarity: float = 0.55
    memory_max_judge_calls_per_message: int = 3  # all judge calls for the facts of one message
    # Chat only gets memories at least this similar to the user's message (0 = no floor). Measured with
    # nomic-embed-text (decisions A57): unrelated questions reach 0.55, so the floor is 0.55.
    memory_min_relevance: float = 0.55
    memory_top_k: int = 5  # memories added to one answer
    memory_max_per_user: int = 200
    memory_context_messages: int = 3  # messages before the user's message shown to the extractor
    # The summary paragraph is written again at most this often after NEW memories (decisions A70).
    # A deleted or changed memory does not wait.
    memory_summary_min_seconds: int = 180
    # Who writes the memories: "groq" (small cloud), "ollama" (local, nothing leaves the PC), or
    # empty = memory is not collected. With groq the user's message is sent to Groq.
    memory_extraction_provider: Literal["groq", "ollama", ""] = "groq"

    # Project tracking (decisions A72 to A78). Who reads project chats and proposes updates: "groq",
    # "ollama", empty = switched off, or not set = the same as MEMORY_EXTRACTION_PROVIDER. With groq the
    # text of the chat (without code blocks and secrets) is sent to Groq.
    project_tracking_provider: Literal["groq", "ollama", ""] | None = None
    project_tracking_max_runs_per_day: int = 30  # per user, all projects together
    project_tracking_quiet_minutes: int = 5  # a chat is read after this long without a message
    project_tracking_min_new_messages: int = 4  # ...and only if it has at least this many new messages
    project_tracking_retry_minutes: int = 15  # a failed run is tried once more after this long
    project_tracking_max_messages_per_run: int = 40  # newest messages sent to the model in one run
    project_tracking_max_facts: int = 150  # accepted facts per project
    project_tracking_max_pending: int = 40  # waiting suggestions per project
    project_tracking_state_debounce_seconds: int = 8  # several accepts in a row become one new state

    # What a chat of a project is told about it: board, plan, notes, state, summaries (decisions A102).
    project_context_tokens: int = Field(default=900, ge=300, le=3000)
    # More accepted facts than PROJECT_FACTS_ALL: each chat gets only the PROJECT_FACTS_TOP_K closest
    # to the message (by embedding), still within PROJECT_CONTEXT_TOKENS.
    project_facts_all: int = Field(default=20, ge=1, le=200)
    project_facts_top_k: int = Field(default=10, ge=1, le=50)

    # Two entities of the same type this similar are merged (0 to 1). 0 = merge equal names only.
    entity_merge_similarity: float = 0.93
    # Between this and the value above, the model is asked "same thing?" (decisions A42).
    entity_merge_ask_similarity: float = 0.85
    merge_max_questions: int = 20  # pairs asked per document (10 pairs in one call)
    known_names_limit: int = 40  # names already known, given to the model while extracting
    link_max_entities: int = 40  # sent to the one linking call per document
    link_max_relations: int = 15  # new cross-piece relations kept per document
    # An entity with more relations than this is a "hub": only a few of them are followed in chat.
    retrieval_hub_degree: int = 8
    retrieval_hub_neighbours: int = 4
    # Graph screens: how many entities are sent if not said, the most that is ever sent, and the
    # size of the small graph of one chat answer.
    graph_view_default_nodes: int = 120
    graph_view_max_nodes: int = 500
    graph_focus_max_nodes: int = 40

    # Task mode, the multi-agent module (FR-18 to FR-22; decisions A84 to A99). Fast defaults.
    agent_max_subtasks: int = Field(default=3, ge=1, le=4)  # the planner makes 1 to this many
    agent_max_review_loops: int = Field(default=1, ge=0, le=2)  # BR-5: never more than 2
    agent_max_model_calls_per_task: int = Field(default=8, ge=1)
    agent_max_web_searches_per_task: int = Field(default=3, ge=0, le=5)
    agent_step_timeout_seconds: float = Field(default=120, gt=0)  # one attempt of one step
    agent_task_timeout_seconds: float = Field(default=45, gt=0)  # the whole task (local only: at least 420)
    agent_retry_delay_seconds: float = Field(default=2.0, ge=0)  # wait before a step is tried again
    agent_max_tasks_per_day: int = Field(default=20, ge=0)  # per user, counted from 00:00 UTC
    agent_local_only: bool = False  # true: every step stays on Ollama, no cloud model at all

    # Web search through Tavily, for normal chat ("Web" chip) and Task mode. Off without a key.
    tavily_api_key: SecretStr = SecretStr("")
    web_search_enabled: bool = True
    web_search_max_per_day: int = Field(default=30, ge=0)  # per user, chat and Task mode together
    web_search_max_results: int = Field(default=4, ge=1, le=10)
    web_search_timeout_seconds: float = Field(default=10, gt=0)
    # With "Web" on, a normal chat reply is written by at least this tier (low = local, medium = small
    # cloud, high = strong cloud). A deliberate change to FR-21 (decisions A101).
    web_answer_min_tier: Literal["low", "medium", "high"] = "medium"

    # Routing and cost log (FR-23): US dollars for one Tavily credit. 0 = searches are counted as free.
    web_search_price_per_credit: float = Field(default=0.0, ge=0)

    # Local defaults for the services Docker will run later.
    # Docker maps the container's 5432 to port 5433 on your PC (a Windows PostgreSQL uses 5432).
    # 127.0.0.1, not "localhost": "localhost" tries IPv6 first, and Docker only listens on IPv4.
    database_url: str = "postgresql+psycopg://synoras:synoras_password@127.0.0.1:5433/synoras"
    redis_url: str = "redis://127.0.0.1:6379/0"

    # The address of the website (frontend). Only this origin may call the API from a browser
    # (CORS, decisions A18). Change it if the frontend runs on another address or port.
    frontend_origin: str = "http://localhost:3000"

    # Login tokens (decisions A16). The secret signs every token, so it must be long and private.
    # Empty by default so the app and tests start without a .env; login then answers 503
    # with a clear message instead of issuing weak tokens.
    jwt_secret: SecretStr = SecretStr("")
    access_token_expire_minutes: int = 60

    # The /docs page (the list of all endpoints). Set to false when the app is put online.
    api_docs_enabled: bool = True

    # New accounts from one network address in one hour. 0 = no limit.
    register_limit_per_hour: int = Field(default=10, ge=0)

    # The /dev test endpoints: off (404) unless switched on, and then for administrators only.
    dev_endpoints_enabled: bool = False

    # PDF reports (FR-24): the small Node program in reports/ draws them.
    report_node_command: str = "node"
    reports_dir: Path = ENV_FILE.parent.parent / "reports"
    report_timeout_seconds: int = Field(default=30, ge=5, le=300)
    reports_per_hour: int = Field(default=10, ge=1, le=1000)  # per user

    # Password reset links made by an administrator. Email is optional and off: with no SMTP_HOST
    # the link is only shown to the administrator.
    reset_link_minutes: int = Field(default=60, ge=5, le=1440)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""


    @field_validator("ollama_base_url")
    @classmethod
    def use_ipv4_for_this_computer(cls, value: str) -> str:
        """"localhost" tries IPv6 first and waits about 2 seconds before using IPv4 (BUG-06)."""
        return value.replace("//localhost:", "//127.0.0.1:")

    @property
    def tracking_provider(self) -> str:
        """The provider for project tracking: its own setting, or else the memory one. "" = off."""
        if self.project_tracking_provider is None:
            return self.memory_extraction_provider
        return self.project_tracking_provider


@lru_cache
def get_settings() -> Settings:
    """Read .env once and reuse the same Settings object afterwards."""
    return Settings()
