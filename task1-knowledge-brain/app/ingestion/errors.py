"""Errors raised while discovering or reading support articles."""


class IngestionError(Exception):
    """Base error for sitemap and crawl failures that stop the job."""


class SitemapError(IngestionError):
    """The sitemap could not be fetched or parsed."""
