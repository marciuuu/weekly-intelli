"""Coleta de itens via RSS/Atom, com fallback para Google News RSS."""

from __future__ import annotations

import calendar
import html
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote_plus

import feedparser
import requests
import yaml

log = logging.getLogger(__name__)

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "sources.yaml"
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


@dataclass
class Settings:
    lookback_days: int = 7
    max_items_per_source: int = 10
    request_timeout_seconds: int = 20
    user_agent: str = "Mozilla/5.0 (compatible; WeeklyIntelDigest/1.1)"


@dataclass
class Source:
    name: str
    category: str
    url: str
    fallback_domain: str | None = None
    force_fallback: bool = False


@dataclass
class Item:
    title: str
    link: str
    source: str
    category: str
    published: datetime
    summary: str = ""
    via_fallback: bool = False


@dataclass
class CollectionResult:
    items: list[Item] = field(default_factory=list)
    # nome da fonte -> "native" | "google_news" | "failed"
    status: dict[str, str] = field(default_factory=dict)

    @property
    def total_sources(self) -> int:
        return len(self.status)

    @property
    def failed_sources(self) -> list[str]:
        return [name for name, st in self.status.items() if st == "failed"]

    @property
    def active_sources(self) -> int:
        return self.total_sources - len(self.failed_sources)

    def health_summary(self) -> str:
        """Resumo discreto de saúde dos feeds para exibição no rodapé."""
        if not self.status:
            return ""
        base = f"Coleta: {self.active_sources}/{self.total_sources} fontes ativas"
        if self.failed_sources:
            label = "indisponível" if len(self.failed_sources) == 1 else "indisponíveis"
            return f"{base} ({label}: {', '.join(self.failed_sources)})"
        return base


def load_config(path: Path | str = DEFAULT_CONFIG) -> tuple[Settings, list[Source]]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    settings = Settings(**(data.get("settings") or {}))
    sources: list[Source] = []
    for cat in data.get("categories") or []:
        if not cat.get("enabled", True):
            continue
        for s in cat.get("sources") or []:
            sources.append(
                Source(
                    name=s["name"],
                    category=cat["name"],
                    url=s["url"],
                    fallback_domain=s.get("fallback_domain"),
                    force_fallback=bool(s.get("force_fallback", False)),
                )
            )
    return settings, sources


def google_news_url(domain: str, days: int) -> str:
    q = quote_plus(f"site:{domain} when:{days}d")
    if domain.endswith(".br") or ".com.br" in domain:
        return f"https://news.google.com/rss/search?q={q}&hl=pt-BR&gl=BR&ceid=BR:pt-419"
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def _clean(text: str, limit: int = 600) -> str:
    text = html.unescape(_TAG_RE.sub(" ", text or ""))
    text = _WS_RE.sub(" ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _entry_date(entry) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)


def _fetch_feed(url: str, settings: Settings):
    headers = {
        "User-Agent": settings.user_agent,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    }
    for attempt in range(2):
        resp = requests.get(url, headers=headers, timeout=settings.request_timeout_seconds)
        if resp.status_code in (429, 503) and attempt == 0:
            time.sleep(5)  # rate limit: uma nova tentativa
            continue
        break
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    if not feed.entries:
        raise ValueError("feed sem entradas válidas")
    return feed


def _parse_entries(feed, source: Source, cutoff: datetime, now: datetime, limit: int, via_fallback: bool) -> list[Item]:
    items: list[Item] = []
    for e in feed.entries:
        date = _entry_date(e)
        link = e.get("link")
        title = _clean(e.get("title", ""), 300)
        if not date or not link or not title:
            continue
        if date < cutoff or date > now + timedelta(hours=1):
            continue
        summary = _clean(e.get("summary") or e.get("description") or "")
        if via_fallback:
            # No Google News o "summary" apenas repete o título/fonte.
            summary = ""
        items.append(Item(title, link, source.name, source.category, date, summary, via_fallback))
    items.sort(key=lambda i: i.published, reverse=True)
    return items[:limit]


def collect_source(source: Source, settings: Settings, now: datetime) -> tuple[list[Item], str]:
    """Coleta uma fonte. Nunca levanta exceção; retorna (itens, status)."""
    cutoff = now - timedelta(days=settings.lookback_days)
    native = ("native", source.url, False)
    attempts: list[tuple[str, str, bool]] = []
    if source.fallback_domain:
        gnews = ("google_news", google_news_url(source.fallback_domain, settings.lookback_days), True)
        if source.force_fallback:
            log.info("[%s] feed nativo ignorado (force_fallback) -> Google News primeiro", source.name)
            attempts = [gnews, native]  # nativo vira último recurso
        else:
            attempts = [native, gnews]
    else:
        attempts = [native]

    for kind, url, via_fallback in attempts:
        try:
            feed = _fetch_feed(url, settings)
            items = _parse_entries(feed, source, cutoff, now, settings.max_items_per_source, via_fallback)
            if via_fallback:
                log.warning("[%s] usando Google News RSS (fallback): %d itens", source.name, len(items))
            else:
                log.info("[%s] feed nativo OK: %d itens nos últimos %d dias", source.name, len(items), settings.lookback_days)
            return items, kind
        except Exception as exc:  # noqa: BLE001 - feed ruim não pode quebrar a execução
            nxt = " -> tentando fallback Google News" if kind == "native" and source.fallback_domain else ""
            log.warning("[%s] falha em %s (%s): %s%s", source.name, kind, url, exc, nxt)
    log.error("[%s] fonte ignorada: todas as tentativas falharam", source.name)
    return [], "failed"


def collect(config_path: Path | str = DEFAULT_CONFIG, now: datetime | None = None) -> CollectionResult:
    now = now or datetime.now(timezone.utc)
    settings, sources = load_config(config_path)
    result = CollectionResult()
    with ThreadPoolExecutor(max_workers=6) as pool:
        outputs = list(pool.map(lambda s: collect_source(s, settings, now), sources))
    seen: set[str] = set()
    for source, (items, status) in zip(sources, outputs):
        result.status[source.name] = status
        for item in items:
            key = item.link.split("?")[0].rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            result.items.append(item)
    result.items.sort(key=lambda i: i.published, reverse=True)
    log.info("Coleta finalizada: %d itens — %s", len(result.items), result.health_summary())
    return result
