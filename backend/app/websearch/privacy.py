"""What may be sent to the search service (decisions A94).

The query writer only ever sees the user's own messages. This is the second wall, in code:

  * a query holding a password, key or card number (memory/safety.py) is not sent at all;
  * e-mail addresses, long numbers and the user's own name are removed;
  * any run of words copied from a memory, a document, a project note or project state is removed;
  * names written in those private texts ("Ali Raza") are removed;
  * if too little is left to search for, nothing is sent.

Code cannot recognise every possible name, so this lowers the risk and does not remove it: the
chat shows the exact query that was sent.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.memory.safety import secret_in
from app.models.document import Document, DocumentChunk
from app.models.memory import Memory
from app.models.project import Project, ProjectNote
from app.models.tracking import ProjectFact
from app.models.user import User

MAX_WORDS = 20
MAX_CHARS = 200
COPIED_RUN = 4  # this many words in a row taken from a private text
MAX_CHUNKS = 3000

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_NUMBER = re.compile(r"\+?\d[\d\s()-]{7,}\d")  # phone and account numbers (9 digits or more)
_FULL_NAME = re.compile(r"\b[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+)+\b")
_NAMED = re.compile(r"\b(?:name is|named|called)[ \t]+([A-Z][a-z]+)")
_SENTENCE_STARTERS = {"The", "User", "My", "A", "An", "I", "He", "She", "They", "We", "It"}
_FILLER = {"a", "an", "the", "of", "to", "in", "on", "for", "and", "or", "is", "are", "my", "me", "i", "what", "how", "its", "it"}


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def private_texts(db: Session, user_id: int) -> list[str]:
    """Everything of this user that must not appear in a search query."""
    texts = list(db.scalars(select(Memory.text).where(Memory.user_id == user_id)))
    projects = select(Project.project_id).where(Project.user_id == user_id)
    texts += list(db.scalars(select(Project.description).where(Project.user_id == user_id)))
    texts += [f"{t} {c}" for t, c in db.execute(
        select(ProjectNote.title, ProjectNote.content).where(ProjectNote.project_id.in_(projects))
    )]
    texts += list(db.scalars(select(ProjectFact.text).where(ProjectFact.project_id.in_(projects))))
    texts += list(db.scalars(
        select(DocumentChunk.text).join(Document, Document.document_id == DocumentChunk.document_id)
        .where(Document.user_id == user_id).limit(MAX_CHUNKS)
    ))
    return [t for t in texts if t]


def names_of(db: Session, user_id: int) -> list[str]:
    user = db.get(User, user_id)
    if user is None:
        return []
    return [*user.name.split(), user.email.split("@")[0]]


def clean_query(query: str, *, private: list[str], names: list[str]) -> str | None:
    """The query that may be sent, or None when nothing safe is left."""
    text = " ".join(query.split())[: MAX_CHARS * 2]
    if not text or secret_in(text):
        return None
    text = _EMAIL.sub(" ", text)
    text = _NUMBER.sub(lambda m: " " if sum(c.isdigit() for c in m.group()) >= 9 else m.group(), text)
    words = text.split()
    plain = [_norm(w) for w in words]
    drop: set[int] = set()

    own = {_norm(n) for n in names if len(_norm(n)) >= 3}
    drop.update(i for i, w in enumerate(plain) if w in own)

    def remove(run: list[str]) -> None:
        for start in range(len(plain) - len(run) + 1):
            if plain[start : start + len(run)] == run:
                drop.update(range(start, start + len(run)))

    for source in private:
        tokens = [t for t in (_norm(w) for w in source.split()) if t]
        joined = f" {' '.join(tokens)} "
        if 2 <= len(tokens) <= COPIED_RUN:  # a very short private text, copied whole
            remove(tokens)
        for start in range(len(plain) - COPIED_RUN + 1):
            run = plain[start : start + COPIED_RUN]
            if all(run) and f" {' '.join(run)} " in joined:
                drop.update(range(start, start + COPIED_RUN))
        for match in _FULL_NAME.findall(source):
            parts = match.split()
            while parts and parts[0] in _SENTENCE_STARTERS:
                parts = parts[1:]
            if len(parts) >= 2:
                remove([_norm(p) for p in parts])
        for name in _NAMED.findall(source):
            remove([_norm(name)])

    kept = [w for i, w in enumerate(words) if i not in drop][:MAX_WORDS]
    result = " ".join(kept)[:MAX_CHARS].strip(" \"'.,;:-")
    meaningful = [w for w in (_norm(w) for w in result.split()) if len(w) > 1 and w not in _FILLER]
    return result if len(meaningful) >= 2 else None
