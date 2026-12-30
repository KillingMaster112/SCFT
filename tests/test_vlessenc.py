"""Regression tests for /vless-enc (VLESS encryption) + outbound Auto.

Sumber fitur: vendor SC 1FORCR NEXUS V.1FSC.228 (VLESS encryption) dan
V.1FSC.234 (XRAY_OUTBOUND_DOMAIN_STRATEGY=Auto, happyEyeballs + direct-udp).
"""
import json
import os
import re
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from lib import scft

KEYS = {
    "decryption": "mlkem768x25519plus.native.600s." + "A" * 43,
    "encryption": "mlkem768x25519plus.native.0rtt." + "B" * 43,
}
DB = {
    "domain": "ws.example.org",
    "users": {"demo": {"uuid": "demo-id", "password": "pw", "created": "2026-12-28"}},
    "geo": {"city": "Test"},
}


class VlessEncTest(unittest.TestCase):
    def card(self, *, html=False, enc=KEYS):
        with patch.object(scft, "slowdns", return_value=(None, None)), \
             patch.object(scft, "bot_name", return_value="testbot"), \
             patch.object(scft, "vlessenc_enabled", return_value=enc):
            return scft.card(dict(DB), "demo", html=html)

    def test_card_links_carry_encryption_key(self):
        plain = self.card()
        lines = plain.splitlines()
        for label, port in (("ENC TLS", 443), ("ENC Non-TLS", 80)):
            url = lines[lines.index(label) + 1]
            link = urlsplit(url)
            self.assertEqual((link.scheme, link.port), ("vless", port))
            q = parse_qs(link.query)
            self.assertEqual(q["path"], ["/vless-enc"])
            self.assertEqual(q["encryption"], [KEYS["encryption"]])
            self.assertEqual(q["type"], ["ws"])
            self.assertEqual(q["security"], ["tls" if port == 443 else "none"])
        self.assertIn("PATH ENC : /vless-enc", plain)
        self.assertIn("ENC KEY  : %s" % KEYS["encryption"], plain)
        self.assertIn("ws, grpc, upgrade, xhttp, enc", plain)

    def test_card_has_no_enc_rows_when_disabled(self):
        for html in (False, True):
            card = self.card(html=html, enc=None)
            self.assertNotIn("ENC TLS", card)
            self.assertNotIn("ENC Non-TLS", card)
            self.assertNotIn("PATH ENC", card)
            self.assertNotIn("ENC KEY", card)
            self.assertIn("ws, grpc, upgrade, xhttp", card)
            self.assertNotIn("xhttp, enc", card)

    def test_write_xray_inbound_and_auto_outbound(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "xray.json")
            with patch.object(scft, "XRAY_CFG", path), \
                 patch.object(scft, "vlessenc_enabled", return_value=KEYS):
                scft.write_xray(dict(DB), DB["users"])
            with open(path) as f:
                cfg = json.load(f)
        tags = [i["tag"] for i in cfg["inbounds"]]
        self.assertEqual(tags.count("vless-enc"), 1)
        enc = cfg["inbounds"][tags.index("vless-enc")]
        self.assertEqual(enc["listen"], "127.0.0.1")
        self.assertEqual(enc["port"], scft.XRAY_PORTS["vless-enc"])
        self.assertEqual(enc["protocol"], "vless")
        self.assertEqual(enc["settings"]["decryption"], KEYS["decryption"])
        self.assertEqual([c["id"] for c in enc["settings"]["clients"]], ["demo-id"])
        self.assertEqual(enc["streamSettings"]["wsSettings"]["path"], "/vless-enc")
        # inbound lain tetap decryption none
        plain = cfg["inbounds"][tags.index("vless")]
        self.assertEqual(plain["settings"]["decryption"], "none")
        # outbound Auto: happyEyeballs + direct-udp + rule udp
        ob = {o["tag"]: o for o in cfg["outbounds"]}
        self.assertEqual(ob["direct"]["streamSettings"]["sockopt"]["domainStrategy"], "UseIP")
        he = ob["direct"]["streamSettings"]["sockopt"]["happyEyeballs"]
        self.assertEqual((he["prioritizeIPv6"], he["tryDelayMs"]), (False, 250))
        self.assertEqual(ob["direct-udp"]["streamSettings"]["sockopt"]["domainStrategy"], "UseIPv4v6")
        rules = cfg["routing"]["rules"]
        self.assertEqual(rules[0]["outboundTag"], "block")  # blok IP privat tetap pertama
        self.assertEqual(rules[-1], {"type": "field", "network": "udp", "outboundTag": "direct-udp"})

    def test_write_xray_without_enc(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "xray.json")
            with patch.object(scft, "XRAY_CFG", path), \
                 patch.object(scft, "vlessenc_enabled", return_value=None):
                scft.write_xray(dict(DB), DB["users"])
            with open(path) as f:
                cfg = json.load(f)
        self.assertNotIn("vless-enc", [i["tag"] for i in cfg["inbounds"]])

    def test_nginx_location_only_when_enabled(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "scft.conf")
            with patch.object(scft, "NGINX_CF", path), \
                 patch.object(scft, "cert_paths", return_value=("/c.pem", "/k.pem")), \
                 patch.object(scft, "vlessenc_enabled", return_value=KEYS):
                scft.write_nginx(dict(DB), DB["users"])
            conf = open(path).read()
            self.assertIn("location /vless-enc {", conf)
            self.assertIn("location /.well-known/acme-challenge/ {", conf)
            with patch.object(scft, "NGINX_CF", path), \
                 patch.object(scft, "cert_paths", return_value=("/c.pem", "/k.pem")), \
                 patch.object(scft, "vlessenc_enabled", return_value=None):
                scft.write_nginx(dict(DB), DB["users"])
            self.assertNotIn("location /vless-enc {", open(path).read())

    def test_key_parser_uses_x25519_block(self):
        out = ("Authentication: X25519, not Post-Quantum\n"
               '"decryption": "%s"\n"encryption": "%s"\n\n'
               "Authentication: ML-KEM-768, Post-Quantum\n"
               '"decryption": "%s"\n"encryption": "%s"\n'
               % (KEYS["decryption"], KEYS["encryption"],
                  "mlkem768x25519plus.native.600s." + "C" * 86,
                  "mlkem768x25519plus.native.0rtt." + "D" * 86))
        with tempfile.TemporaryDirectory() as d:
            cfg = os.path.join(d, "vlessenc.json")
            with patch.object(scft, "VLESS_ENC_CFG", cfg), \
                 patch.object(scft, "_ENC_KEYS", None), \
                 patch.object(scft, "xray_bin", return_value="/x"), \
                 patch.object(scft.subprocess, "run") as run:
                run.return_value = type("R", (), {"returncode": 0, "stdout": out})()
                keys = scft.vlessenc_keys(regenerate=True)
                self.assertEqual(keys, KEYS)
                self.assertEqual(json.load(open(cfg)), KEYS)
                self.assertEqual(os.stat(cfg).st_mode & 0o777, 0o600)
                # panggilan berikutnya membaca file, bukan xray lagi
                run.reset_mock()
                patched = patch.object(scft, "_ENC_KEYS", None)
                patched.start()
                try:
                    self.assertEqual(scft.vlessenc_keys(), KEYS)
                finally:
                    patched.stop()
                run.assert_not_called()

    def test_key_regex(self):
        self.assertTrue(scft.ENC_RE.match(KEYS["decryption"]))
        self.assertTrue(scft.ENC_RE.match(KEYS["encryption"]))
        self.assertTrue(scft.ENC_RE.match("mlkem768x25519plus.native.0rtt." + "Z" * 86))
        self.assertFalse(scft.ENC_RE.match("none"))
        self.assertFalse(scft.ENC_RE.match("mlkem768x25519plus.native.0rtt.short"))


if __name__ == "__main__":
    unittest.main()
