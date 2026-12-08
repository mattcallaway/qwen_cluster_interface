"""RT-D5 / AUD-0015: Standing Watch feed parsing must reject DOCTYPE/entity payloads regardless of position."""
from __future__ import annotations

import pytest

from app.services.orchestration import standing_watch as sw

GOOD_RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>First post</title><link>https://example.org/1</link><guid>g1</guid></item>
<item><title>Second post</title><link>https://example.org/2</link><guid>g2</guid></item></channel></rss>"""


def test_valid_rss_still_parses():
    entries = sw._parse_feed_entries_safe(GOOD_RSS)
    assert [e["title"] for e in entries] == ["First post", "Second post"]


def test_doctype_at_start_rejected():
    xml = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "x">]><rss><channel><item><title>&a;</title></item></channel></rss>'
    with pytest.raises(sw.StandingWatchError):
        sw._parse_feed_entries_safe(xml)


def test_doctype_hidden_after_4kib_padding_rejected():
    """The old head-only (first 4096 chars) guard was bypassable by padding the prolog with a comment."""
    padding = "<!--" + ("x" * 6000) + "-->"
    xml = (
        '<?xml version="1.0"?>' + padding +
        '<!DOCTYPE r [<!ENTITY a "EXPANDED">]><rss><channel><item><title>&a;</title><link>https://e.org/1</link></item></channel></rss>'
    )
    with pytest.raises(sw.StandingWatchError):
        sw._parse_feed_entries_safe(xml)
