from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fund_agent.datasource import EastmoneyClient


class EastmoneyClientCacheTest(unittest.TestCase):
    def test_cached_text_reuses_recent_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            client = EastmoneyClient()
            client.cache_dir = Path(temp_dir)
            url = "https://example.test/demo"

            with patch.object(client, "_get_text", return_value="payload") as mocked:
                first = client._get_text_cached(url, ttl_seconds=60, cache_key="demo")
                second = client._get_text_cached(url, ttl_seconds=60, cache_key="demo")

            self.assertEqual(first, "payload")
            self.assertEqual(second, "payload")
            self.assertEqual(mocked.call_count, 1)


if __name__ == "__main__":
    unittest.main()
