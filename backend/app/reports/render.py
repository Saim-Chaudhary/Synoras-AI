"""Turning a report (plain data) into PDF bytes with the small Node program in reports/.

The text is cleaned here first: the built-in PDF fonts only hold Western characters.
"""

import json
import logging
import re
import shutil
import subprocess

from app.core.config import Settings
from app.memory.safety import secret_in

logger = logging.getLogger(__name__)

CELL_LIMIT = 300
TEXT_LIMIT = 4000
HIDDEN = "[hidden: looks like a password or key]"
REPLACED_NOTE = "Some characters (for example non-Latin scripts or emoji) cannot be shown by the PDF font and were replaced with ?."

# common symbols that have a plain spelling
_PLAIN = str.maketrans({"\u2192": "->", "\u2190": "<-", "\u2265": ">=", "\u2264": "<=", "\u2212": "-",
                        "\u2713": "yes", "\u2714": "yes", "\u00a0": " ", "\t": " ", "\r": ""})
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")


class ReportError(Exception):
    """kind is one of: node_missing, failed."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


NODE_MISSING = ReportError("node_missing", "Node not available. Install Node.js and run npm install in the reports folder.")
FAILED = ReportError("failed", "Report generation failed, retry.")


class Cleaner:
    """Makes every text safe to print, and remembers whether a character had to be replaced."""

    def __init__(self) -> None:
        self.replaced = False

    def __call__(self, text, limit: int = TEXT_LIMIT) -> str:
        text = "" if text is None else str(text)
        if secret_in(text):
            return HIDDEN
        text = _CONTROL.sub("", text.translate(_PLAIN)).strip()
        if len(text) > limit:
            text = text[: limit - 3].rstrip() + "..."
        printable = text.encode("cp1252", errors="replace").decode("cp1252")
        self.replaced = self.replaced or printable != text
        return printable


def clean_report(report: dict) -> dict:
    clean = Cleaner()
    sections = []
    for section in report["sections"]:
        out = {"heading": clean(section["heading"], 200)}
        for name in ("paragraphs", "bullets"):
            if section.get(name):
                out[name] = [clean(text) for text in section[name]]
        table = section.get("table")
        if table and table["rows"]:
            out["table"] = {
                "columns": table["columns"],
                "widths": table["widths"],
                "rows": [[clean(cell, CELL_LIMIT) for cell in row] for row in table["rows"]],
            }
        sections.append(out)
    result = {
        "title": clean(report["title"], 200),
        "user": clean(report["user"], 100),
        "date": report["date"],
        "sections": sections,
    }
    notes = [clean(note) for note in report.get("notes", [])]
    result["notes"] = notes + [REPLACED_NOTE] if clean.replaced else notes
    return result


def render_pdf(report: dict, settings: Settings) -> bytes:
    """Run `node index.js` with the report on stdin. One retry, then a clear error."""
    node = shutil.which(settings.report_node_command)
    folder = settings.reports_dir
    if node is None or not (folder / "index.js").is_file() or not (folder / "node_modules" / "pdfkit").is_dir():
        raise NODE_MISSING
    data = json.dumps(clean_report(report)).encode()
    for attempt in (1, 2):
        try:
            # no shell, and nothing of the user's is in the arguments: the content only goes to stdin
            done = subprocess.run(
                [node, "index.js"], input=data, capture_output=True, cwd=folder,
                timeout=settings.report_timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            logger.warning("The PDF program timed out (try %s)", attempt)
            continue
        except OSError as error:
            logger.warning("Node could not be started: %s", type(error).__name__)
            raise NODE_MISSING from None
        if done.returncode == 0 and done.stdout.startswith(b"%PDF"):
            return done.stdout
        logger.warning("The PDF program failed with code %s (try %s)", done.returncode, attempt)
    raise FAILED
