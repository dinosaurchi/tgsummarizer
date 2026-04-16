from __future__ import annotations

import logging
import re
import typing
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser

logger = logging.getLogger(__name__)

# Matches http(s) URLs
_URL_RE = re.compile(r"https?://[^\s\]>\"')]+")

# Skip these — no useful text content to fetch
_SKIP_URL_PREFIXES = (
    "https://t.me/",
    "https://telegram.me/",
)

_TWITTER_PREFIXES = (
    "https://x.com/",
    "https://twitter.com/",
)

_MAX_URL_CONTENT_CHARS = 3000
_FETCH_TIMEOUT_SECONDS = 8


class _TextExtractor(HTMLParser):
    """Minimal HTML → plain text extractor."""

    _SKIP_TAGS: typing.ClassVar[frozenset[str]] = frozenset(
        {"script", "style", "head", "noscript", "nav", "footer", "header"}
    )

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            stripped = data.strip()
            if stripped:
                self._parts.append(stripped)

    def get_text(self) -> str:
        return " ".join(self._parts)


@dataclass(frozen=True)
class TranscriptLine:
    timestamp: datetime
    display_name: str
    text_content: str


def render_markdown(*, title: str, lines: list[TranscriptLine]) -> str:
    """Render transcript lines to markdown (legacy format)."""
    output = [f"# {title}", ""]
    for line in lines:
        ts = line.timestamp.isoformat()
        speaker = line.display_name or "Unknown"
        text = line.text_content.strip() or "[empty message]"
        output.append(f"- [{ts}] **{speaker}**: {text}")
    output.append("")
    return "\n".join(output)


class TranscriptRenderer:
    """Renders Telegram messages to markdown transcript format."""

    async def fetch_url_contents(self, messages: list[dict]) -> dict[str, str]:
        """Fetch text content of public URLs found in messages.

        Returns a dict mapping URL → extracted text (capped at _MAX_URL_CONTENT_CHARS).
        URLs that fail or are skipped are omitted from the result.
        """
        import httpx

        urls: list[str] = []
        seen: set[str] = set()
        for msg in messages:
            text = msg.get("text_content") or ""
            for url in _URL_RE.findall(text):
                if url not in seen and not url.startswith(_SKIP_URL_PREFIXES):
                    seen.add(url)
                    urls.append(url)

        if not urls:
            return {}

        result: dict[str, str] = {}
        async with httpx.AsyncClient(
            timeout=_FETCH_TIMEOUT_SECONDS,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; TelegramSummaryBot/1.0)"},
        ) as client:
            for url in urls:
                try:
                    if url.startswith(_TWITTER_PREFIXES):
                        text = await self._fetch_twitter_oembed(client, url)
                    else:
                        text = await self._fetch_html_content(client, url)
                    if text:
                        result[url] = text[:_MAX_URL_CONTENT_CHARS]
                        logger.debug("Fetched URL content: %s (%d chars)", url, len(result[url]))
                except Exception as e:
                    logger.debug("Failed to fetch URL %s: %s", url, e)

        return result

    async def _fetch_twitter_oembed(self, client, url: str) -> str:
        """Fetch tweet content via the oEmbed API.

        For X Articles (tweets whose <p> body is only a t.co link), fetches
        the article title from X's server-side OG meta tags using the
        Twitterbot user agent (which triggers server-side rendering).
        """
        resp = await client.get(f"https://publish.twitter.com/oembed?url={url}")
        resp.raise_for_status()
        data = resp.json()
        author = data.get("author_name", "")
        html = data.get("html", "")

        # Detect X Article: the <p> body of the tweet contains only a t.co URL.
        # The oEmbed blockquote template always appends "— Author Date" outside
        # the <p>, so we specifically inspect the <p> content.
        p_match = re.search(r"<p[^>]*>(.*?)</p>", html, re.DOTALL | re.IGNORECASE)
        if p_match:
            p_parser = _TextExtractor()
            p_parser.feed(p_match.group(1))
            p_text = " ".join(p_parser.get_text().split())
            tco_urls = re.findall(r"https?://t\.co/\S+", p_text)
            non_url_in_p = re.sub(r"https?://\S+", "", p_text).strip()
            if tco_urls and not non_url_in_p:
                # X Article: fetch the title via Twitterbot UA (server-side OG meta)
                title = await self._fetch_x_article_title(client, url)
                tco_display = " ".join(tco_urls)
                if title and author:
                    return f'X Article by {author}: "{title}" (link: {tco_display})'
                if title:
                    return f'X Article: "{title}" (link: {tco_display})'
                return f"X Article by {author} (link: {tco_display})" if author else tco_display

        # Regular tweet: extract full blockquote text
        parser = _TextExtractor()
        parser.feed(html)
        tweet_text = " ".join(parser.get_text().split())
        if author and tweet_text:
            return f"Tweet by {author}: {tweet_text}"
        return tweet_text

    async def _fetch_x_article_title(self, _client, url: str) -> str:
        """Fetch the og:title of an X Article using the Twitterbot user agent.

        X serves server-rendered OG meta tags to recognised social bots, which
        includes the article title even for JS-rendered articles.
        Uses a dedicated client so the Twitterbot UA is not mixed with the
        shared Mozilla UA from the caller's client.
        """
        import httpx

        try:
            async with httpx.AsyncClient(
                timeout=_FETCH_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers={"User-Agent": "Twitterbot/1.0"},
            ) as bot_client:
                resp = await bot_client.get(url)
                resp.raise_for_status()
                html = resp.text
                # X puts the article title in og:description (not og:title).
                # Try both attribute orderings.
                for prop in ("og:description", "og:title"):
                    m = re.search(
                        rf'<meta[^>]+property=["\']{prop}["\'][^>]+content=["\']([^"\']+)',
                        html,
                    ) or re.search(
                        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']{prop}["\']',
                        html,
                    )
                    if m:
                        title = m.group(1).strip()
                        # Skip the generic "Username (@handle) on X" og:title
                        if prop == "og:title" and " on X" in title:
                            continue
                        return title
                return ""
        except Exception as e:
            logger.debug("Failed to fetch X article title for %s: %s", url, e)
            return ""

    async def _fetch_html_content(self, client, url: str) -> str:
        """Fetch and extract text from an HTML page, with og:description fallback."""
        resp = await client.get(url)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "text/plain" in content_type:
            return " ".join(resp.text.split())
        if "text/html" not in content_type:
            return ""
        html = resp.text
        # Try main body text extraction
        parser = _TextExtractor()
        parser.feed(html)
        text = " ".join(parser.get_text().split())
        if len(text) > 200:
            return text
        # Fallback: og:description + og:title
        title_m = re.search(
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html
        )
        desc_m = re.search(
            r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)', html
        )
        parts = []
        if title_m:
            parts.append(title_m.group(1))
        if desc_m:
            parts.append(desc_m.group(1))
        return " — ".join(parts) if parts else text

    def render(
        self,
        messages: list[dict],
        chat_id: int,
        topic: str | None,
        range_start: datetime,
        range_end: datetime,
        url_contents: dict[str, str] | None = None,
    ) -> str:
        """Render messages to markdown transcript format.

        Each message dict should have keys matching TelegramMessage model fields:
        - telegram_created_at: datetime
        - from_display_name: str
        - from_username: str | None
        - text_content: str | None
        - has_media: bool
        - media_kind: str | None
        - media_filename: str | None
        """
        output: list[str] = []
        output.append("# Telegram Transcript Export")
        output.append("")
        output.append(f"- Chat ID: {chat_id}")
        output.append(f"- Topic: {topic or 'general'}")
        output.append(f"- Range: {range_start.isoformat()} → {range_end.isoformat()}")
        output.append(f"- Message count: {len(messages)}")
        output.append("")
        output.append("## Messages")
        output.append("")

        for msg in messages:
            ts = msg.get("telegram_created_at")
            if ts is None:
                continue
            ts_str = ts.strftime("%Y-%m-%d %H:%M:%S %z")

            display_name = msg.get("from_display_name") or "Unknown"
            username = msg.get("from_username")
            speaker = f"{display_name} (@{username})" if username else display_name

            text = msg.get("text_content")
            has_media = msg.get("has_media", False)
            media_kind = msg.get("media_kind")
            media_filename = msg.get("media_filename")

            if text:
                output.append(f"[{ts_str}] {speaker}: {text}")
                if has_media and media_kind:
                    media_desc = media_filename or media_kind
                    output.append(f"[{ts_str}] {speaker}: [{media_kind}: {media_desc}]")
                # Inline fetched content for any URLs in this message
                if url_contents:
                    for url in _URL_RE.findall(text):
                        if url in url_contents:
                            output.append(f"  [URL content from {url}]: {url_contents[url]}")
            elif has_media and media_kind:
                media_desc = media_filename or media_kind
                output.append(f"[{ts_str}] {speaker}: [{media_kind}: {media_desc}]")
            # If no text and no media, skip the message entirely

        output.append("")
        return "\n".join(output)
