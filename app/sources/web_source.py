from app.sources.base import BaseSource, Document


class WebSource(BaseSource):
    source_type = "web"

    def fetch(self, **kwargs) -> list[Document]:
        raise NotImplementedError("WebSource is not implemented yet")