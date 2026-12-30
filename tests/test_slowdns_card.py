"""Regression tests for 1FTunnel guidance on the SCFT account card."""
import unittest
from html import escape
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from lib import scft


class SlowDnsCardTest(unittest.TestCase):
    def card(self, *, html=False, enabled=True):
        db = {
            "domain": "ws.example.org",
            "users": {"demo": {"uuid": "demo-id", "created": "2026-12-28"}},
            "geo": {"city": "Test"},
        }
        dns = ("ns.example.org", "ab" * 32) if enabled else (None, None)
        with patch.object(scft, "slowdns", return_value=dns), \
             patch.object(scft, "bot_name", return_value="testbot"), \
             patch.object(scft, "vlessenc_enabled", return_value=None):
            return scft.card(db, "demo", html=html)

    def test_record_choice_is_separate_from_the_import_url(self):
        plain = self.card()
        lines = plain.splitlines()
        url = lines[lines.index("SlowDNS (1FTunnel)") + 1]
        link = urlsplit(url)
        self.assertEqual((link.scheme, link.port), ("vless", 80))
        self.assertEqual(parse_qs(link.query), {
            "type": ["ws"], "security": ["none"], "path": ["/vless"],
            "host": ["ws.example.org"], "encryption": ["none"],
            "slowdns": ["ns.example.org"], "slowdnskey": ["ab" * 32],
        })
        for html, value in ((False, "1FT5"), (True, "<code>1FT5</code>")):
            with self.subTest(html=html):
                card = self.card(html=html)
                section = card.split("〔 SLOWDNS 〕", 1)[1].split("〔 HOST INFORMATION 〕", 1)[0]
                self.assertIn("Tipe DNS : %s (TXT, pilih setelah impor)" % value, section)
                if html:
                    self.assertIn("<code>%s</code>" % escape(url, quote=False), card.splitlines())

    def test_no_type_hint_without_slowdns(self):
        for html in (False, True):
            card = self.card(html=html, enabled=False)
            self.assertNotIn("1FT5", card)
            self.assertNotIn("SlowDNS (1FTunnel)", card)
            self.assertNotIn("〔 SLOWDNS 〕", card)
