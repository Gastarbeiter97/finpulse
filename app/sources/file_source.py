from pathlib import Path

from pypdf import PdfReader

from app.sources.base import BaseSource, Document


class FileSource(BaseSource):
    source_type = "file"

    def _read_pdf(self, path: Path) -> str:
        reader = PdfReader(str(path))
        parts = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(parts).strip()

    def _read_text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def _read(self, path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self._read_pdf(path)
        elif suffix == ".txt":
            return self._read_text(path)
        elif suffix == ".md":
            return self._read_text(path)
        else:
            raise ValueError(f"Unsupported file type: {suffix}")

    def fetch(self, directory: str, **kwargs) -> list[Document]:
        base = Path(directory)
        if not base.is_dir():
            raise FileNotFoundError(base)
        docs = []
        for p in sorted(base.iterdir()):
            if not p.is_file():
                continue
            content = self._read(p)
            if not content:
                continue
            docs.append(Document(
                content=content,
                title=p.stem,
                source_type=self.source_type,
                source_ref=str(p),
                metadata={"suffix": p.suffix, "size":p.stat().st_size}
            ))
        return docs