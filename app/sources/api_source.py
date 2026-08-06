from app.sources.base import BaseSource, Document


class ApiSource(BaseSource):
    source_type = "api"

    def fetch(self, **kwargs) -> list[Document]:
        raise NotImplementedError("ApiSource is not implemented yet")