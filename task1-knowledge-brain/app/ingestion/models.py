
"""Documents produced by sitemap discovery and page parsing."""

from pydantic import BaseModel, Field, HttpUrl, ConfigDict, field_validator


class ImageAsset(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    src: HttpUrl
    alt: str = ""
    description: str | None = None


class SitemapEntry(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    loc: HttpUrl
    lastmod: str | None = None
    changefreq: str | None = None
    priority: float | None = Field(default=None, ge=0, le=1)


class FetchFailure(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: HttpUrl
    status_code: int | None = Field(default=None, ge=100, le=599)
    error: str = Field(min_length=1)


class ParsedPage(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: HttpUrl
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    metadata: dict[str, str] = Field(default_factory=dict)
    images: list[ImageAsset] = Field(default_factory=list)
    page_type: str = Field(min_length=1)


class IngestReport(BaseModel):
    discovered: int = Field(ge=0)
    selected: int = Field(ge=0)
    pages: list[ParsedPage] = Field(default_factory=list)
    failures: list[FetchFailure] = Field(default_factory=list)
    robots_warning: str | None = None

    @field_validator("selected")
    @classmethod
    def selected_cannot_exceed_discovered(cls, value, info):
        discovered = info.data.get("discovered")

        if discovered is not None and value > discovered:
            raise ValueError("Selected pages cannot exceed discovered pages")

        return value
