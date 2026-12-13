
"""Image extraction, Claude Vision processing and persistent caching."""

import base64
import hashlib
import logging
from urllib.parse import urljoin, urlparse

import anthropic
import httpx
from bs4 import Tag
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database.connection import SessionLocal
from app.database.models import ImageCache
from app.ingestion.models import ImageAsset

logger = logging.getLogger(__name__)

PROMPT_VERSION = "v1"

VISION_PROMPT = (
    "Analyze this support article image. "
    "Extract visible text, error messages, "
    "configuration steps, and useful details. "
    "Do not guess unreadable information."
)


def extract_images(container: Tag, page_url: str) -> list[ImageAsset]:
    """Extract unique, valid HTTP(S) image references."""

    images: list[ImageAsset] = []
    seen: set[str] = set()

    for img in container.find_all("img"):
        raw_src = (
            img.get("src")
            or img.get("data-src")
            or img.get("data-lazy-src")
            or ""
        ).strip()

        if not raw_src or raw_src.startswith("data:"):
            continue

        src = urljoin(page_url, raw_src)
        parsed = urlparse(src)

        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            continue

        if src in seen:
            continue

        seen.add(src)

        alt = " ".join((img.get("alt") or "").split())

        images.append(
            ImageAsset(
                src=src,
                alt=alt,
            )
        )

    return images


def get_cache_key(image_hash: str) -> str:
    """Generate a model and prompt version specific cache key."""

    raw_key = (
        f"{image_hash}:"
        f"{settings.anthropic_model}:"
        f"{PROMPT_VERSION}"
    )

    return hashlib.sha256(
        raw_key.encode("utf-8")
    ).hexdigest()


def get_cached_description(cache_key: str) -> str | None:
    """Retrieve an existing image description from MySQL."""

    try:
        with SessionLocal() as db:
            cached = db.scalar(
                select(ImageCache).where(
                    ImageCache.cache_key == cache_key
                )
            )

            if cached:
                logger.info(
                    "Image cache hit: %s",
                    cache_key[:12],
                )
                return cached.description

    except SQLAlchemyError:
        logger.exception("Image cache lookup failed")

    return None


def save_cached_description(
    image_hash: str,
    cache_key: str,
    image_url: str,
    description: str,
    input_tokens: int,
    output_tokens: int,
) -> None:
    """Persist a successful Claude Vision response."""

    try:
        with SessionLocal() as db:
            cached = ImageCache(
                cache_key=cache_key,
                image_hash=image_hash,
                image_url=image_url,
                description=description,
                model=settings.anthropic_model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

            db.add(cached)
            db.commit()

            logger.info(
                "Image description cached: %s",
                cache_key[:12],
            )

    except SQLAlchemyError:
        logger.exception("Unable to save image cache")
        # Cache failure should not invalidate a successful
        # Claude Vision response.


def describe_image(image: ImageAsset) -> str | None:
    """Describe an image using Claude Vision with MySQL caching."""

    image_url = str(image.src)

    if not image_url.startswith("https://"):
        return None

    try:
        response = httpx.get(
            image_url,
            timeout=15,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 "
                    "(compatible; KnowledgeBrain/1.0)"
                )
            },
        )

        response.raise_for_status()

        image_bytes = response.content

        if len(image_bytes) > 5 * 1024 * 1024:
            logger.warning("Image exceeds 5 MB: %s", image_url)
            return None

        media_type = response.headers.get(
            "content-type", ""
        ).split(";")[0].lower()

        allowed_types = {
            "image/jpeg",
            "image/png",
            "image/gif",
            "image/webp",
        }

        if media_type not in allowed_types:
            logger.warning("Unsupported image type: %s", media_type)
            return None

        # Identify identical image content.
        image_hash = hashlib.sha256(image_bytes).hexdigest()

        cache_key = get_cache_key(image_hash)

        # Return cached information without calling Claude.
        cached_description = get_cached_description(cache_key)

        if cached_description:
            return cached_description

        # Only require Claude credentials after a cache miss.
        if not settings.anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY is missing.")

        encoded_image = base64.b64encode(
            image_bytes
        ).decode("utf-8")

        client = anthropic.Anthropic(
            auth_token=settings.anthropic_api_key,
            base_url=settings.anthropic_base_url,
        )

        result = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=2000,
            thinking={"type": "disabled"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": encoded_image,
                            },
                        },
                        {
                            "type": "text",
                            "text": VISION_PROMPT,
                        },
                    ],
                }
            ],
        )

        logger.info(
            "Vision usage: input=%s, output=%s, stop=%s",
            result.usage.input_tokens,
            result.usage.output_tokens,
            result.stop_reason,
        )

        if result.stop_reason != "end_turn":
            logger.warning(
                "Incomplete vision response: %s",
                image_url,
            )
            return None

        descriptions = [
            block.text
            for block in result.content
            if block.type == "text"
        ]

        description = "\n".join(descriptions).strip()

        if not description:
            logger.warning(
                "Claude returned no text description: %s",
                image_url,
            )
            return None

        # Store successful descriptions for future reuse.
        save_cached_description(
            image_hash=image_hash,
            cache_key=cache_key,
            image_url=image_url,
            description=description,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
        )

        return description

    except Exception as error:
        logger.exception(
            "Image processing failed for %s: %s",
            image_url,
            error,
        )
        return None
