import re
from dataclasses import dataclass

CHUNK_SIZE = 900
OVERLAP = 150

HEADING_RE = re.compile(r"^#{1,6}\s+.*$", re.MULTILINE)

@dataclass
class Chunk:
    index: int
    content: str

def _split_by_headings(text: str) -> list[str]:
    """Mətni başlıqlar üzrə bölür. Başlıq yoxdursa bütöv mətn qaytarır."""
    positions = [m.start() for m in HEADING_RE.finditer(text)]
    if not positions:
        return [text]

    if positions[0] > 0:
        positions.insert(0, 0)

    sections = []
    for i, start in enumerate(positions):
        end = positions[i + 1] if i + 1 < len(positions) else len(text)
        section = text[start:end].strip()
        if section:
            sections.append(section)
    return sections


def _split_by_size(text: str) -> list[str]:
    """Uzun mətni CHUNK_SIZE ölçüsündə, OVERLAP ilə bölür."""
    if len(text) < CHUNK_SIZE:
        return [text]
    parts = []
    start = 0
    while start < len(text):
        end = start + CHUNK_SIZE
        parts.append(text[start:end].strip())
        start = end - OVERLAP
    return parts

def chunk_document(title: str, text: str) -> list[Chunk]:
    """Sənədi chunk-lara bölür və hər birinə başlıq prefiksi əlavə edir."""
    sections = _split_by_headings(text)
    chunks = []
    idx = 0
    for section in sections:
        for part in _split_by_size(section):
            if not part:
                continue
            content = f"{title} · {part}"
            chunks.append(Chunk(index=idx, content=content))
            idx += 1
    return chunks