"""离线覆盖关注列表获取、重试、签到入口及通知。"""
import unittest
from unittest.mock import call, patch

import run
from tieba_client import LIKE_URL, TiebaClient


FIRST = {"id": "1", "name": "测试甲"}
SECOND = {"id": "2", "name": "测试乙"}


def page(*items, more="0"):
    return {"forum_list": {"non-gconforum": list(items)}, "has_more": more}


class FavoritesTest(unittest.TestCase):
    def setUp(self):
        # 仅使用模拟响应，测试期间不访问贴吧及企业微信。
        self.enterContext(patch("run.parse_args", return_value="test-only"))
        self.enterContext(patch.object(TiebaClient, "get_tbs", return_value="test-tbs"))
        self.sleep = self.enterContext(patch("time.sleep"))
        self.request = self.enterContext(patch.object(TiebaClient, "_request"))
        self.sign = self.enterContext(patch.object(
            TiebaClient, "sign_forum", return_value={"status": "success"}
        ))
        self.notify = self.enterContext(patch("run.wechat_notify.send_markdown"))

    def assert_failed(self):
        with self.assertRaises(SystemExit) as error:
            run.cli()
        self.assertEqual(error.exception.code, 1)
        self.sign.assert_not_called()
        self.notify.assert_called_once()
        message = self.notify.call_args.args[0]
        self.assertIn("获取关注列表失败", message)
        self.assertNotIn("签到成功", message)
        self.assertNotIn("test-only", message)

    def test_empty_list_is_a_failure_after_two_retries(self):
        self.request.return_value = page()
        self.assert_failed()
        self.assertEqual(self.request.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(60), call(180)])

    def test_empty_list_from_client_is_never_a_success(self):
        with patch.object(TiebaClient, "get_favorites", return_value=[]):
            self.assert_failed()

    def test_empty_list_recovers_without_duplicate_notifications(self):
        self.request.side_effect = [page(), page(), page(FIRST)]
        run.cli()
        self.sign.assert_called_once_with("1", "测试甲", "test-tbs")
        self.notify.assert_called_once()
        self.assertIn("签到成功：**1**", self.notify.call_args.args[0])

    def test_terminal_page_error_does_not_sign_partial_list(self):
        self.request.side_effect = [page(FIRST, more=1), None, {}, {"error_code": "4"}]
        self.assert_failed()
        self.assertIn("第 2 页", self.notify.call_args.args[0])
        self.assertEqual([c.args[2]["page_no"] for c in self.request.call_args_list],
                         ["1", "2", "2", "2"])

    def test_page_retry_keeps_completed_pages_and_handles_both_groups(self):
        last_page = {"forum_list": {"gconforum": SECOND, "non-gconforum": [FIRST]}}
        self.request.side_effect = [page(FIRST, more="1"), page(), last_page]
        run.cli()
        self.assertEqual(self.sign.call_args_list, [
            call("1", "测试甲", "test-tbs"), call("2", "测试乙", "test-tbs")
        ])
        self.assertEqual([c.args[2]["page_no"] for c in self.request.call_args_list],
                         ["1", "2", "2"])
        for req in self.request.call_args_list:
            self.assertEqual(req.args[:2], (LIKE_URL, "post"))
            self.assertEqual(req.kwargs["retry"], 1)
        self.notify.assert_called_once()

    def test_repeated_page_cannot_loop_forever(self):
        self.request.return_value = page(FIRST, more="1")
        self.assert_failed()
        self.assertEqual(self.request.call_count, 4)

    def test_invalid_response_cannot_be_reported_as_success(self):
        for result in (None, {}, {"forum_list": []}, page({}), page(FIRST, more="bad"),
                       {"error_code": "1", "error_msg": "test-only", **page(FIRST)}):
            with self.subTest(result=result):
                self.notify.reset_mock()
                self.request.reset_mock()
                self.request.return_value = result
                self.assert_failed()
                self.assertEqual(self.request.call_count, 3)

    def test_already_signed_is_a_valid_result(self):
        self.request.return_value = page(FIRST)
        self.sign.return_value = {"status": "exist", "message": "已签到"}
        run.cli()
        self.request.assert_called_once()
        self.notify.assert_called_once()
        self.assertIn("已经签到：1", self.notify.call_args.args[0])
