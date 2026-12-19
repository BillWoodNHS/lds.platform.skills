"""Tests for guardrails/hooks/shell_parse.py. Run with: python -m unittest discover -s tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "guardrails" / "hooks"))
import shell_parse  # noqa: E402


class RedirectionTests(unittest.TestCase):
    def test_redirections_are_reported(self):
        cases = {
            "git commit -F - < .env": [("", "<", ".env")],
            "git commit -F - 0< .env": [("0", "<", ".env")],
            "gh api x --input - <<< body": [("", "<<<", "body")],
            "git push 2>&1": [("2", ">&", "1")],
            "git push > log 2>&1": [("", ">", "log"), ("2", ">&", "1")],
            "git commit -m 'a < b'": [],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(shell_parse.redirections(shell_parse.tokenise(command)), expected)

    def test_only_descriptor_copies_count_as_duplicates(self):
        self.assertTrue(shell_parse.is_fd_duplicate(("2", ">&", "1")))
        self.assertTrue(shell_parse.is_fd_duplicate(("", ">&", "2")))
        self.assertFalse(shell_parse.is_fd_duplicate(("", ">&", "log")))
        self.assertFalse(shell_parse.is_fd_duplicate(("", "<", ".env")))


class SubstitutionTests(unittest.TestCase):
    def test_substitutions_outside_single_quotes(self):
        cases = {
            'git commit -m "$(cat .env)"': ["cat .env"],
            "git commit -m `cat .env`": ["cat .env"],
            "git commit -m 'Fix `foo` and $(bar)'": [],
            'git commit -m "a \\$(b)"': [],
            'x "$(a "$(b)")"': ['a "$(b)"'],
            "x $(a (b) c)": ["a (b) c"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(shell_parse.substitutions(command), expected)

    def test_here_document_body_is_not_searched(self):
        command = "git commit -m \"$(cat <<'EOF'\nUse $(make) here\nEOF\n)\""
        self.assertEqual([s.strip() for s in shell_parse.substitutions(command)], ["cat <<'EOF'"])

    def test_unclosed_substitution_raises(self):
        for command in ('x "$(a"', "x `a"):
            with self.subTest(command=command):
                with self.assertRaises(ValueError):
                    shell_parse.substitutions(command)


class HereDocumentTests(unittest.TestCase):
    def test_here_document_without_its_end_raises(self):
        # Otherwise every line after `<<EOF` would be dropped, and could hide a command.
        with self.assertRaises(ValueError):
            shell_parse.strip_heredocs("git commit -m 'a <<EOF'\ngit push -f")

    def test_ended_here_document_is_dropped(self):
        self.assertEqual(shell_parse.strip_heredocs("cat <<'EOF'\ngit push -f\nEOF\nls"), "cat <<'EOF'\nls")


class PrefixTests(unittest.TestCase):
    def test_wrapper_option_values_are_skipped(self):
        cases = {
            "nice -n 10 git push": ["git", "push"],
            "timeout 30 git push": ["git", "push"],
            "timeout -s KILL 30 git push": ["git", "push"],
            "stdbuf -o L git push": ["git", "push"],
            "xargs -n 1 git push": ["git", "push"],
            "sudo -u someone git push": ["git", "push"],
            "env -S 'git push -f'": ["git", "push", "-f"],
            "env --split-string='git push' origin": ["git", "push", "origin"],
            "GIT_TRACE=1 git push": ["git", "push"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(shell_parse.split_prefixes(shell_parse.tokenise(command))[1], expected)


if __name__ == "__main__":
    unittest.main()
