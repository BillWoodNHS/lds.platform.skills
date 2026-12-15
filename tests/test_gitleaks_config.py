"""Tests for guardrails/gitleaks.toml. Needs the gitleaks binary (on PATH or in $GITLEAKS).

Fake secrets are assembled at run time, so this file never contains one and
the repo's own secrets scan stays clean.
"""

import json
import os
import random
import shutil
import string
import subprocess
import tempfile
import unittest
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "guardrails" / "gitleaks.toml"
GITLEAKS = os.environ.get("GITLEAKS") or shutil.which("gitleaks")


def fake(alphabet: str, length: int, seed: int) -> str:
    rng = random.Random(seed)
    return "".join(rng.choice(alphabet) for _ in range(length))


ALNUM = string.ascii_letters + string.digits
PEM = ("-----BEGIN " + "PRIVATE KEY-----\n"
       + "\n".join(fake(ALNUM + "+/", 64, 7 + i) for i in range(6))
       + "\n-----END " + "PRIVATE KEY-----\n")
GITHUB_TOKEN = "gh" + "p_" + fake(ALNUM, 36, 11)
PASSWORD = "Pw" + fake(ALNUM, 14, 13)


@unittest.skipUnless(GITLEAKS, "gitleaks is not installed")
class GitleaksConfigTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def findings(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        report = self.root / "report.json"
        subprocess.run([GITLEAKS, "dir", "--no-banner", "--config", str(CONFIG), "--report-format", "json",
                        "--report-path", str(report), str(path)], capture_output=True, text=True)
        return [f["RuleID"] for f in json.loads(report.read_text(encoding="utf-8") or "[]")]

    def test_password_in_profile_is_caught(self):
        text = f"demo:\n  outputs:\n    prod:\n      type: snowflake\n      password: {PASSWORD}\n"
        self.assertIn("lds-hardcoded-db-secret", self.findings("profiles.yml", text))

    def test_passphrase_in_profile_is_caught(self):
        text = f"demo:\n  outputs:\n    prod:\n      private_key_passphrase: '{PASSWORD}'\n"
        self.assertIn("lds-hardcoded-db-secret", self.findings("profiles.yml", text))

    def test_env_var_in_profile_is_allowed(self):
        text = "demo:\n  outputs:\n    prod:\n      password: \"{{ env_var('SNOWFLAKE_PASSWORD') }}\"\n"
        self.assertEqual(self.findings("profiles.yml", text), [])

    def test_placeholder_in_profile_is_allowed(self):
        self.assertEqual(self.findings("profiles.yml", "demo:\n  password: changeme\n"), [])

    def test_private_key_is_caught(self):
        self.assertTrue(self.findings("keys/rsa_key.p8", PEM))

    def test_github_token_is_caught_even_in_sql(self):
        self.assertTrue(self.findings("models/example.sql", f"select '{GITHUB_TOKEN}' as t\n"))

    def test_hashed_key_in_sql_is_allowed(self):
        text = "select\n  data_point_key,\n  '" + fake("0123456789abcdef", 64, 17) + "' as expected\n"
        self.assertEqual(self.findings("models/example.sql", text), [])


if __name__ == "__main__":
    unittest.main()
