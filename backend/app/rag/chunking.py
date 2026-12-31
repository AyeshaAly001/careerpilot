"""Section-aware chunking: a chunk never spans two CV sections, so citations stay meaningful."""

import re
from dataclasses import dataclass

HEADINGS = {
    "summary": "Summary", "profile": "Summary", "professional summary": "Summary",
    "about": "Summary", "about me": "Summary", "objective": "Summary",
    "experience": "Experience", "work experience": "Experience",
    "professional experience": "Experience", "employment": "Experience",
    "employment history": "Experience", "work history": "Experience",
    "education": "Education", "academic background": "Education",
    "skills": "Skills", "technical skills": "Skills", "core skills": "Skills",
    "key skills": "Skills", "projects": "Projects", "personal projects": "Projects",
    "selected projects": "Projects", "certifications": "Certifications",
    "certificates": "Certifications", "awards": "Awards", "achievements": "Awards",
    "publications": "Publications", "languages": "Languages", "interests": "Interests",
    "volunteering": "Volunteering", "volunteer experience": "Volunteering",
}  # fmt: skip


@dataclass
class ChunkData:
    ordinal: int
    section: str
    page: int
    text: str


def _heading(line: str) -> str | None:
    key = re.sub(r"[^a-z ]", "", line.lower().replace("&", "and")).strip()
    return HEADINGS.get(key)


def chunk_pages(pages: list[str], max_chars: int = 600) -> list[ChunkData]:
    chunks: list[ChunkData] = []
    section, buffer, buffer_page = "Header", [], 1

    def flush(overlap: bool = False) -> None:
        nonlocal buffer
        text = "\n".join(buffer).strip()
        if text:
            chunks.append(ChunkData(len(chunks), section, buffer_page, text))
        # Carry the last line over so a bullet keeps the context just before it.
        buffer = buffer[-1:] if overlap and len(buffer) > 1 and len(buffer[-1]) < 200 else []

    for page_number, page in enumerate(pages, 1):
        for raw in page.splitlines():
            line = re.sub(r"\s+", " ", raw).strip()
            if not line:
                continue
            if heading := _heading(line):
                flush()
                section, buffer_page = heading, page_number
                continue
            # A single run-on line (common in PDFs) can exceed the limit by itself.
            for part in re.findall(rf".{{1,{max_chars}}}(?:\s|$)|.{{1,{max_chars}}}", line):
                if buffer and sum(map(len, buffer)) + len(part) > max_chars:
                    flush(overlap=True)
                    buffer_page = page_number
                if not buffer:
                    buffer_page = page_number
                buffer.append(part.strip())
    flush()
    return chunks
