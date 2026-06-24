from dataclasses import dataclass, field


@dataclass
class PageConfig:
    id: str
    filename: str


@dataclass
class Config:
    base_url: str = ""
    api_key: str = ""
    pages: list[PageConfig] = field(default_factory=list)


@dataclass
class PageMetadata:
    filename: str
    title: str
    outline_url: str
    last_pulled_at: str
    outline_updated_at: str

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "title": self.title,
            "outline_url": self.outline_url,
            "last_pulled_at": self.last_pulled_at,
            "outline_updated_at": self.outline_updated_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "PageMetadata":
        return cls(
            filename=d.get("filename", ""),
            title=d.get("title", ""),
            outline_url=d.get("outline_url", ""),
            last_pulled_at=d.get("last_pulled_at", ""),
            outline_updated_at=d.get("outline_updated_at", ""),
        )
