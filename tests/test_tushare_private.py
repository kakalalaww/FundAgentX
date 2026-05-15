from __future__ import annotations

import os
import unittest
from unittest.mock import Mock, patch

from fund_agent.tushare_init import init_tushare_pro_with_private_endpoint
from fund_agent.tushare_private import (
    DEFAULT_TUSHARE_HTTP_URL,
    WORKSPACE_TUSHARE_CONFIG_PATH,
    has_tushare_credentials,
    _load_workspace_tushare_config,
    resolve_tushare_http_url,
    resolve_tushare_token,
)


class TusharePrivateTest(unittest.TestCase):
    def test_http_url_defaults_to_private_endpoint(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_tushare_http_url(), DEFAULT_TUSHARE_HTTP_URL)

    def test_http_url_prefers_workspace_config_over_env(self) -> None:
        with patch.dict(os.environ, {"TUSHARE_HTTP_URL": "http://example.test/"}, clear=True), patch(
            "fund_agent.tushare_private._load_workspace_tushare_config",
            return_value={"http_url": "http://workspace.test/"},
        ):
            self.assertEqual(resolve_tushare_http_url(), "http://workspace.test/")

    def test_token_prefers_explicit_value(self) -> None:
        with patch.dict(os.environ, {"TUSHARE_TOKEN": "env-token"}, clear=True), patch(
            "fund_agent.tushare_private._load_workspace_tushare_config",
            return_value={"token": "config-token"},
        ):
            self.assertEqual(resolve_tushare_token("abc"), "abc")

    def test_token_prefers_workspace_config_over_env(self) -> None:
        with patch.dict(os.environ, {"TUSHARE_TOKEN": "env-token"}, clear=True), patch(
            "fund_agent.tushare_private._load_workspace_tushare_config",
            return_value={"token": "config-token"},
        ):
            self.assertEqual(resolve_tushare_token(), "config-token")

    def test_token_raises_when_missing(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch("fund_agent.tushare_private._load_workspace_tushare_config", return_value={}):
            with self.assertRaises(ValueError):
                resolve_tushare_token()

    def test_workspace_private_config_exists(self) -> None:
        self.assertTrue(WORKSPACE_TUSHARE_CONFIG_PATH.exists())

    def test_workspace_private_config_is_usable(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(has_tushare_credentials())
            self.assertEqual(resolve_tushare_http_url(), DEFAULT_TUSHARE_HTTP_URL)
            self.assertTrue(bool(resolve_tushare_token()))

    def test_private_endpoint_initializer_sets_http_url(self) -> None:
        pro = Mock()
        with patch("fund_agent.tushare_init.ts.pro_api", return_value=pro) as pro_api:
            result = init_tushare_pro_with_private_endpoint(token="token-1", http_url="http://private.test/")

        pro_api.assert_called_once_with("token-1")
        self.assertIs(result, pro)
        self.assertEqual(pro._DataApi__http_url, "http://private.test/")


if __name__ == "__main__":
    unittest.main()
