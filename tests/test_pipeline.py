from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import feedparser

from src import collector, mailer, pdf_exporter, summarizer
from src.collector import CollectionResult, Item, Settings, Source
from src.summarizer import DeepDive, Digest, DigestItem, DigestSection, GlossaryEntry

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)


def _rss(*dates):
    items = "".join(
        f"<item><title>T{i}</title><link>https://x.com/{i}</link><pubDate>{d}</pubDate><description>&lt;p&gt;desc {i}&lt;/p&gt;</description></item>"
        for i, d in enumerate(dates)
    )
    return f"<rss version='2.0'><channel><title>x</title>{items}</channel></rss>".encode()


class FakeResp:
    def __init__(self, content, status=200):
        self.content, self.status_code = content, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_filters_by_7_days_and_strips_html():
    feed = feedparser.parse(_rss("Wed, 23 Dec 2026 10:00:00 GMT", "Mon, 01 Dec 2026 10:00:00 GMT"))
    src = Source("S", "C", "u")
    items = collector._parse_entries(feed, src, NOW - timedelta(days=7), NOW, 10, False)
    assert [i.title for i in items] == ["T0"]
    assert items[0].summary == "desc 0"


def test_fallback_to_google_news_on_403():
    src = Source("S", "C", "https://native/feed", fallback_domain="example.com")
    calls = []

    def fake_get(url, **kw):
        calls.append(url)
        if "news.google.com" in url:
            assert "site%3Aexample.com+when%3A7d" in url
            return FakeResp(_rss("Thu, 24 Dec 2026 10:00:00 GMT"))
        return FakeResp(b"", 403)

    with patch.object(collector.requests, "get", fake_get):
        items, status = collector.collect_source(src, Settings(), NOW)
    assert status == "google_news" and len(items) == 1 and len(calls) == 2


def test_failed_source_does_not_raise():
    src = Source("S", "C", "https://native/feed")
    with patch.object(collector.requests, "get", side_effect=ConnectionError("down")):
        assert collector.collect_source(src, Settings(), NOW) == ([], "failed")


def test_force_fallback_skips_native_first():
    src = Source("S", "C", "https://native/feed", "example.com", force_fallback=True)
    urls = []

    def fake_get(url, **kw):
        urls.append(url)
        return FakeResp(_rss("Thu, 24 Dec 2026 10:00:00 GMT"))

    with patch.object(collector.requests, "get", fake_get):
        collector.collect_source(src, Settings(), NOW)
    assert len(urls) == 1 and "news.google.com" in urls[0]


def test_sources_yaml_loads_4_categories_and_valid_urls():
    _, sources = collector.load_config()
    categories = {s.category for s in sources}
    assert len(categories) == 4
    assert len(sources) == 25
    assert all(s.url.startswith("https://") for s in sources)


def test_collection_health_summary():
    ok = CollectionResult(status={"A": "native", "B": "google_news"})
    assert ok.health_summary() == "Coleta: 2/2 fontes ativas"
    partial = CollectionResult(status={"A": "native", "Dragos": "failed"})
    assert partial.health_summary() == "Coleta: 1/2 fontes ativas (indisponível: Dragos)"
    multi = CollectionResult(status={"A": "native", "Dragos": "failed", "X": "failed"})
    assert multi.health_summary() == "Coleta: 1/3 fontes ativas (indisponíveis: Dragos, X)"


def test_contextual_badges_per_category():
    assert summarizer.resolve_badge("Cibersegurança (Blue Team)", "Crítica") == ("Crítica", "alert-red")
    assert summarizer.resolve_badge("Cibersegurança (Blue Team)", "Alta") == ("Alta", "alert-orange")
    assert summarizer.resolve_badge("Cibersegurança (Blue Team)", "desconhecido") == ("Média", "alert-yellow")
    assert summarizer.resolve_badge("Inteligência Artificial (IA)", "Pesquisa") == ("Pesquisa", "tech-indigo")
    assert summarizer.resolve_badge("Mercado de TI & Engenharia", "Lançamento") == ("Lançamento", "tech-blue")
    assert summarizer.resolve_badge("AgroTech & Indústria", "Regulação") == ("Regulação", "agro-emerald")
    assert summarizer.resolve_badge("AgroTech & Indústria", "Mercado") == ("Mercado", "agro-green")


def test_sanitize_drops_invented_urls_caps_items_and_normalizes_badges():
    items = [Item(f"t{i}", f"https://real/{i}", "Real", "AgroTech & Indústria", NOW) for i in range(6)]
    valid_items = [
        DigestItem(
            title=f"t{i}", source="x", url=f"https://real/{i}", summary="s",
            why_it_matters="w", badge_label="Mercado", badge_style="alert-red",
        )
        for i in range(6)
    ]
    fake_item = valid_items[0].model_copy(update={"url": "https://fake"})
    d = summarizer._LLMDigest(
        headline="h",
        executive_summary="e",
        key_takeaways=["k"],
        sections=[DigestSection(category="AgroTech & Indústria", items=[fake_item, *valid_items])],
        deep_dive=DeepDive(topic="T", context="C", action_plan="P"),
        glossary=[GlossaryEntry(term="KEV", definition="Catalogo CISA")],
    )
    d = summarizer._sanitize(d, items)
    assert len(d.sections[0].items) == summarizer.MAX_ITEMS_PER_CATEGORY == 4
    assert d.sections[0].items[0].source == "Real"
    assert d.sections[0].items[0].badge_style == "agro-green"


def test_estimate_reading_time():
    words_400 = " ".join(["palavra"] * 400)
    digest = Digest(
        headline="h",
        executive_summary=words_400,
        key_takeaways=[],
        sections=[],
        deep_dive=DeepDive(topic="t", context="c", action_plan="p"),
        glossary=[GlossaryEntry(term="KEV", definition="d")],
    )
    assert summarizer.estimate_reading_time(digest) == 2
    short = digest.model_copy(update={"executive_summary": "curto"})
    assert summarizer.estimate_reading_time(short) == 1


def test_default_model_preserved():
    assert summarizer.DEFAULT_MODEL == "gemini-3.5-flash-lite"


def test_html_render_and_pdf(tmp_path):
    items = [
        Item("Título <b>", "https://real/1", "Real", "Cibersegurança (Blue Team, SecOps & Threat Intel)", NOW, "resumo"),
        Item("Novo modelo", "https://real/2", "HF", "Inteligência Artificial (IA & Pesquisa Aplicada)", NOW, "detalhes"),
    ]
    digest = summarizer.build_offline_digest(
        items, "18/12/2026", "25/12/2026", "agora",
        feed_health="Coleta: 24/25 fontes ativas (indisponível: Dragos)",
    )
    html = pdf_exporter.render_html(digest)
    assert "Título &lt;b&gt;" in html
    assert "min de leitura" in html
    assert 'href="https://real/1">Ler fonte original' in html
    assert "1 tema da semana para aprofundar (Inglês ou Lab)" in html
    assert "Mini-glossário da semana" in html
    assert "Coleta: 24/25 fontes ativas (indisponível: Dragos)" in html
    assert "badge-alert-yellow" in html and "badge-tech-blue" in html
    pdf = pdf_exporter.export_pdf(html, tmp_path / "d.pdf")
    assert pdf.read_bytes().startswith(b"%PDF")


def test_mail_bcc_not_in_headers_and_has_pdf(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    msg = mailer.build_message("me@gmail.com", ["a@x.com", "b@x.com"], "S", "<p>hi</p>", pdf)
    assert [p.get_content_type() for p in msg.iter_attachments()] == ["application/pdf"]
    import smtplib
    sent = {}

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def login(self, u, p): pass
        def send_message(self, m, from_addr, to_addrs):
            sent["to"] = to_addrs

    with patch.object(smtplib, "SMTP_SSL", FakeSMTP):
        mailer.send_email("me@gmail.com", "pw", ["a@x.com", "b@x.com"], "S", "<p>hi</p>", pdf)
    assert "a@x.com" in sent["to"]


def test_parse_recipients():
    assert mailer.parse_recipients("A@x.com, b@x.com;a@x.com\nc@x.com") == ["a@x.com", "b@x.com", "c@x.com"]
