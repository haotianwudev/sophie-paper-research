"""Is this PDF readable, and is it the paper it is filed as? Checked on the first pages, locally, before a PDF goes
into raw/ (paper_fetch) and before NotebookLM is asked about it (paper_facts).

From SOPHIE's proposal of 2026-12-25: the file filed as Coval & Shumway 2001 had been, since August, an NBER working
paper on Chicago schools with broken font encoding (/G31/G25...), and NotebookLM was asked about it anyway.

    check(path, title, authors) -> Check(ok, problem, note)
      problem: unreadable (glyph codes instead of text) or the wrong paper (neither the title's words nor an
               author's surname on the first pages): the PDF should not be used
      note:    little text (a scanned PDF: OCR may still read it): use it, but say so
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PAGES = 2
GLYPHS = 20            # more /Gxx codes than this on the first pages: broken font encoding
MIN_LETTERS = 300      # fewer letters: no text layer (scanned)
STOP = set("the a an of and in on for to with from by is are as at its their via using we our evidence new".split())


@dataclass
class Check:
    ok: bool
    problem: str = ""
    note: str = ""


def first_pages(path: Path, pages: int = PAGES) -> str:
    from pypdf import PdfReader

    r = PdfReader(str(path))
    return " ".join((r.pages[i].extract_text() or "") for i in range(min(pages, len(r.pages))))


def _surnames(authors: str) -> list[str]:
    names = [a.strip() for a in re.split(r",|;| and |&", authors or "") if a.strip()]
    return [n.split()[-1].lower() for n in names if len(n.split()[-1]) > 2]


def check(path: Path, title: str = "", authors: str = "") -> Check:
    try:
        text = first_pages(Path(path))
    except Exception as exc:  # noqa: BLE001 - a PDF that does not open is a finding, not a crash
        return Check(False, f"the PDF does not open ({type(exc).__name__}: {str(exc)[:120]})")
    glyphs = len(re.findall(r"/G[0-9a-fA-F]{2}", text))
    letters = sum(c.isalpha() for c in text)
    if glyphs > GLYPHS:
        return Check(False, f"unreadable: the first pages are font glyph codes (/G31/G25...: {glyphs} of them), not "
                            "text, so neither SOPHIE nor NotebookLM can read it")
    note = ""
    if letters < MIN_LETTERS:
        note = (f"little text on the first pages ({letters} letters): probably a scanned PDF; NotebookLM may still "
                "read it, paper_read may not")
    low = text.lower()
    words = [w for w in re.findall(r"[a-z]{4,}", (title or "").lower()) if w not in STOP]
    sur = _surnames(authors)
    if letters >= MIN_LETTERS and len(words) >= 2:
        hit = sum(w in low for w in words) / len(words)
        if hit < 0.5 and not any(s in low for s in sur):
            return Check(False, f"looks like a different paper: the first pages carry neither the title's words "
                                f"({hit:.0%} of them) nor an author's surname ({', '.join(sur) or 'none listed'})")
    return Check(True, note=note)
