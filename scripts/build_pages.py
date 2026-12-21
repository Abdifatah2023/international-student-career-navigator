"""Turn saved copies of official pages into data/official_pages.json.

This was run once, so you do not need to run it to use the app. The app never reads
live web pages. To refresh the text, save each page below from your browser as
<name>.html in one folder and run (needs requirements-dev.txt):

    python -m scripts.build_pages <folder> <date you saved them, YYYY-MM-DD>
"""

import argparse
import json
import re
from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

TARGET = Path(__file__).resolve().parent.parent / "data" / "official_pages.json"

STUDY = "https://studyinthestates.dhs.gov/stem-opt-hub/additional-resources"
# keep: only sections whose heading matches. These pages also cover other visa types.
PAGES = [
    {
        "name": "opt",
        "title": "USCIS: Optional Practical Training (OPT) for F-1 Students",
        "url": "https://www.uscis.gov/working-in-the-united-states/"
        "students-and-exchange-visitors/optional-practical-training-opt-for-f-1-students",
        "keep": r".",
    },
    {
        "name": "manual",
        "title": "USCIS Policy Manual: Practical Training",
        "url": "https://www.uscis.gov/policy-manual/volume-2-part-f-chapter-5",
        "keep": r"^[ABCD]\. ",
    },
    {
        "name": "evidence",
        "title": "USCIS: Checklist of Documents (Initial Evidence) for Form I-765",
        "url": "https://www.uscis.gov/forms/filing-guidance/"
        "checklist-of-required-initial-evidence-for-form-i-765-for-informational-purposes-only",
        "keep": r"^General Requirements|\(c\)\(3\)\([ABC]\)",
    },
    {
        "name": "i983",
        "title": "Study in the States: Form I-983 Overview",
        "url": f"{STUDY}/form-i-983-overview",
        "keep": r".",
    },
    {
        "name": "stem",
        "title": "Study in the States: STEM OPT Extension Overview",
        "url": f"{STUDY}/stem-opt-extension-overview",
        "keep": r".",
    },
]

MAX_CHARS = 900  # small enough that a few passages fit in a quick prompt
BLOCKS = ["h2", "h3", "h4", "p", "li", "tr"]


def _text(node) -> str:
    text = " ".join(node.get_text(" ").split())
    text = re.sub(r"\s*\[\s*\d+\s*\]", "", text)  # footnote marks
    return re.sub(r"\s+([.,;:)])", r"\1", text)


def passages(html: bytes, keep: str) -> list[dict]:
    """Split a page into passages, each inside one section and with its heading."""
    body = BeautifulSoup(html, "html.parser").select_one("main .field--name-body")
    headings: dict[int, str] = {}
    result: list[dict] = []
    for node in body.find_all(BLOCKS):
        if node.name.startswith("h"):
            level = int(node.name[1])
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = _text(node)
            continue
        if node.find_parent(["li", "tr"]):
            continue  # already part of the list item or table row around it
        if node.name == "tr":
            text = " | ".join(filter(None, (_text(c) for c in node.find_all(["td", "th"]))))
        else:
            text = _text(node)
        top = headings[min(headings)] if headings else ""
        if not text or not re.search(keep, top or "(no heading)"):
            continue
        text = f"- {text}" if node.name == "li" else text
        heading = " > ".join(headings[k] for k in sorted(headings))
        last = result[-1] if result else None
        if (
            last
            and last["heading"] == heading
            and len(last["text"]) + len(text) < MAX_CHARS
        ):
            last["text"] += "\n" + text
        else:
            result.append({"heading": heading, "text": text})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the official pages file.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("read_on", type=date.fromisoformat)
    args = parser.parse_args()
    pages = [
        {
            "title": page["title"],
            "url": page["url"],
            "read_on": args.read_on.isoformat(),
            "passages": passages(
                (args.folder / f"{page['name']}.html").read_bytes(), page["keep"]
            ),
        }
        for page in PAGES
    ]
    TARGET.write_text(
        json.dumps(pages, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    for page in pages:
        print(len(page["passages"]), "passages:", page["title"])
