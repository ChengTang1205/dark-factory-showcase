"""The static catalog must serve unmodified, inactive workflows under any base URL."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'brief_runner'))
from brief_workflows import SOURCE, write_workflows


class WorkflowPageTests(unittest.TestCase):
    def test_downloads_and_alternates(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            base = "https://example.test/sub/"
            self.assertEqual(write_workflows(root, base), ["n8n/", "en/n8n/"])
            self.assertTrue((root / "n8n/preview.png").read_bytes().startswith(b"\x89PNG"))
            for folder, prefix in [("n8n/", "../"), ("en/n8n/", "../../")]:
                markup = (root / folder / "index.html").read_text(encoding="utf-8")
                self.assertIn('rel="canonical" href="' + base + folder + '"', markup)
                self.assertIn('hreflang="zh-CN" href="' + base + 'n8n/"', markup)
                self.assertIn('hreflang="en" href="' + base + 'en/n8n/"', markup)
                self.assertEqual(markup.count(' download="'), 3)
                for slug in ["arxiv-digest", "ai-news", "stock-watch"]:
                    file = slug + ".json"
                    self.assertIn(f'href="{prefix}n8n/{file}"', markup)
                    data = (root / "n8n" / file).read_bytes()
                    self.assertEqual(data, (SOURCE / file).read_bytes())
                    self.assertIs(json.loads(data)["active"], False)
