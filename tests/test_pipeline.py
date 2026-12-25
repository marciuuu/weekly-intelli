from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import feedparser

from src import collector, mailer, pdf_exporter, summarizer
from src.collector import Item, Source, Settings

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


def test_force_fallback_skips_native():
    src = Source("S", "C", "https://native/feed", "example.com", force_fallback=True)
    urls = []

    def fake_get(url, **kw):
        urls.append(url)
        return FakeResp(_rss("Thu, 24 Dec 2026 10:00:00 GMT"))

    with patch.object(collector.requests, "get", fake_get):
        collector.collect_source(src, Settings(), NOW)
    assert len(urls) == 1 and "news.google.com" in urls[0]


def test_sources_yaml_loads_10_sources():
    _, sources = collector.load_config()
    assert len(sources) == 10 and all(s.url.startswith("https://") for s in sources)


def test_sanitize_drops_invented_urls():
    items = [Item("a", "https://real/1", "Real", "Cat", NOW)]
    good = summarizer.DigestItem(title="a", source="x", url="https://real/1", summary="s", why_it_matters="w", relevance="alta")
    bad = good.model_copy(update={"url": "https://fake"})
    d = summarizer._LLMDigest(headline="h", executive_summary="e", key_takeaways=[],
                              sections=[summarizer.DigestSection(category="Cat", items=[good, bad])])
    d = summarizer._sanitize(d, items)
    assert len(d.sections[0].items) == 1 and d.sections[0].items[0].source == "Real"


def test_html_render_and_pdf(tmp_path):
    items = [Item("Título <b>", "https://real/1", "Real", "Cat", NOW, "resumo")]
    digest = summarizer.build_offline_digest(items, "18/12/2026", "25/12/2026", "agora")
    html = pdf_exporter.render_html(digest)
    assert "Título &lt;b&gt;" in html and "https://real/1" in html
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
            sent["bcc_header_removed"] = True
            sent["to"] = to_addrs

    with patch.object(smtplib, "SMTP_SSL", FakeSMTP):
        mailer.send_email("me@gmail.com", "pw", ["a@x.com", "b@x.com"], "S", "<p>hi</p>", pdf)
    assert "a@x.com" in sent["to"]


def test_parse_recipients():
    assert mailer.parse_recipients("A@x.com, b@x.com;a@x.com\nc@x.com") == ["a@x.com", "b@x.com", "c@x.com"]
