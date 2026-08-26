import contextlib
import csv
import io
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import finance_cli
import workspace_init


class WorkspaceInitializationTests(unittest.TestCase):
    def test_fresh_workspace_is_complete_valid_and_idempotent(self):
        with tempfile.TemporaryDirectory(prefix="sa-finance-init-") as directory:
            root = Path(directory)
            first = workspace_init.initialize_workspace(root)
            self.assertTrue(first["created_files"])
            self.assertEqual(set(workspace_init.LEDGER_HEADERS), {path.name for path in (root / "records" / "ledger").glob("*.csv")})
            with mock.patch.object(finance_cli, "ROOT", root), contextlib.redirect_stdout(io.StringIO()) as output:
                code = finance_cli.validate_records(Namespace())
            self.assertEqual(code, 0)
            self.assertIn('"valid": true', output.getvalue())

            profile = root / "person" / "profile.yml"
            profile.write_text('{"sentinel": true}\n', encoding="utf-8")
            second = workspace_init.initialize_workspace(root)
            self.assertEqual(second["created_files"], [])
            self.assertEqual(profile.read_text(encoding="utf-8"), '{"sentinel": true}\n')

    def test_headers_match_cli_contract(self):
        for name, required in finance_cli.EXPECTED_HEADERS.items():
            self.assertTrue(set(required).issubset(workspace_init.LEDGER_HEADERS[name]))
        self.assertEqual(workspace_init.INDEX_HEADERS["records/document-index.csv"][0], "source_file_id")


if __name__ == "__main__":
    unittest.main()
