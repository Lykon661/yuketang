# -*- coding: utf-8 -*-
"""自动登录相关的单元测试：不开浏览器、不发网络请求。

运行：python -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import login_helper as lh  # noqa: E402
import videoHelper as vh  # noqa: E402


def cookie(name, value, domain):
    return {"name": name, "value": value, "domain": domain, "path": "/"}


class NormalizeUrlRootTest(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(lh.normalize_url_root("scut"), "https://scut.yuketang.cn/")
        self.assertEqual(lh.normalize_url_root(" scut.yuketang.cn "), "https://scut.yuketang.cn/")
        self.assertEqual(lh.normalize_url_root("https://SCUT.yuketang.cn"), "https://scut.yuketang.cn/")
        self.assertEqual(lh.normalize_url_root("https://scut.yuketang.cn/pro/courselist"), "https://scut.yuketang.cn/")
        self.assertEqual(lh.normalize_url_root('"https://changjiang.yuketang.cn/"'), "https://changjiang.yuketang.cn/")

    def test_empty(self):
        self.assertEqual(lh.normalize_url_root(""), "")
        self.assertEqual(lh.normalize_url_root(None), "")
        self.assertEqual(lh.normalize_url_root("   "), "")


class PickCookiesTest(unittest.TestCase):
    def test_host_and_parent_domain(self):
        cookies = [
            cookie("csrftoken", "c1", "scut.yuketang.cn"),
            cookie("sessionid", "s1", "scut.yuketang.cn"),
            cookie("university_id", "3078", ".yuketang.cn"),
            cookie("sessionid", "other", "www.yuketang.cn"),
            cookie("platform_id", "3", "scut.yuketang.cn"),
        ]
        self.assertEqual(lh.pick_login_cookies(cookies, "scut.yuketang.cn"),
                         {"csrftoken": "c1", "sessionid": "s1", "university_id": "3078"})

    def test_most_specific_wins(self):
        cookies = [cookie("sessionid", "parent", ".yuketang.cn"), cookie("sessionid", "host", "scut.yuketang.cn")]
        self.assertEqual(lh.pick_login_cookies(cookies, "scut.yuketang.cn")["sessionid"], "host")
        cookies.reverse()
        self.assertEqual(lh.pick_login_cookies(cookies, "scut.yuketang.cn")["sessionid"], "host")

    def test_does_not_match_lookalike(self):
        cookies = [cookie("sessionid", "x", "notyuketang.cn"), cookie("sessionid", "y", "yuketang.cn.evil.com")]
        self.assertEqual(lh.pick_login_cookies(cookies, "scut.yuketang.cn"), {})


class CandidateHostsTest(unittest.TestCase):
    def test_order_and_filter(self):
        hosts = lh.candidate_hosts(
            ["https://www.yuketang.cn/web", "about:blank", "https://open.weixin.qq.com/connect/qrconnect"],
            [cookie("sessionid", "s", "scut.yuketang.cn"), cookie("sessionid", "s", ".yuketang.cn")],
            preferred_host="scut.yuketang.cn",
        )
        self.assertEqual(hosts, ["scut.yuketang.cn", "www.yuketang.cn"])

    def test_yuketang_host(self):
        self.assertTrue(lh.is_yuketang_host("scut.yuketang.cn"))
        self.assertFalse(lh.is_yuketang_host("yuketang.cn.evil.com"))


class UpdateConfigTextTest(unittest.TestCase):
    def test_replaces_and_keeps_other_lines(self):
        text = ('# 注释 csrftoken = "不要动"\n'
                'csrftoken = ""\n'
                'url_root = "https://old.yuketang.cn/"  # 旧的\n'
                'study_helper_api_key = "sk-keep"\n')
        out = lh.update_config_text(text, {"csrftoken": "new", "url_root": "https://scut.yuketang.cn/"})
        self.assertIn('csrftoken = "new"\n', out)
        self.assertIn('url_root = "https://scut.yuketang.cn/"\n', out)
        self.assertIn('# 注释 csrftoken = "不要动"', out)
        self.assertIn('study_helper_api_key = "sk-keep"', out)
        self.assertNotIn("自动登录写入", out)

    def test_appends_missing(self):
        out = lh.update_config_text('x = 1', {"sessionid": "abc"})
        self.assertTrue(out.endswith('sessionid = "abc"\n'))
        ns = {}
        exec(out, ns)
        self.assertEqual(ns["sessionid"], "abc")

    def test_multiline_value_is_overridden_by_append(self):
        text = 'raw_cookie = """csrftoken=a;\nsessionid=b"""\n'
        out = lh.update_config_text(text, {"raw_cookie": ""})
        ns = {}
        exec(out, ns)
        self.assertEqual(ns["raw_cookie"], "")

    def test_keeps_crlf_and_escapes(self):
        out = lh.update_config_text('csrftoken = ""\r\nother = 1\r\n', {"csrftoken": 'a"b\\c', "sessionid": "s"})
        self.assertNotIn("\n", out.replace("\r\n", ""))
        ns = {}
        exec(out.replace("\r\n", "\n"), ns)
        self.assertEqual(ns["csrftoken"], 'a"b\\c')
        self.assertEqual(ns["sessionid"], "s")


class WriteConfigValuesTest(unittest.TestCase):
    def test_creates_from_example_then_updates(self):
        with tempfile.TemporaryDirectory() as tmp:
            config_path = os.path.join(tmp, "config_local.py")
            example_path = os.path.join(tmp, "config_local.example.py")
            with open(example_path, "w", encoding="utf-8") as f:
                f.write('csrftoken = ""\nsessionid = ""\nuniversity_id = ""\nurl_root = ""\nraw_cookie = "old=1"\n'
                        'study_helper_api_key = ""\n')
            values = {"url_root": "https://scut.yuketang.cn/", "csrftoken": "c", "sessionid": "s",
                      "university_id": "3078", "raw_cookie": ""}
            lh.write_config_values(values, config_path=config_path, example_path=example_path)
            lh.write_config_values({"study_helper_api_key": "sk"}, config_path=config_path, example_path=example_path)
            lh.write_config_values({"sessionid": "s2"}, config_path=config_path, example_path=example_path)
            ns = {}
            with open(config_path, encoding="utf-8") as f:
                exec(f.read(), ns)
            self.assertEqual(ns["url_root"], "https://scut.yuketang.cn/")
            self.assertEqual(ns["sessionid"], "s2")
            self.assertEqual(ns["raw_cookie"], "")
            self.assertEqual(ns["study_helper_api_key"], "sk")
            self.assertFalse(os.path.exists(config_path + ".tmp"))


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._text = payload if isinstance(payload, str) else json.dumps(payload)

    def text(self):
        return self._text


class FakeRequest:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(url)
        for prefix, response in self.routes.items():
            if url.startswith(prefix):
                return response
        return FakeResponse(404, "")


class FakePage:
    def __init__(self, url):
        self.url = url


class FakeContext:
    def __init__(self, cookies, urls, routes):
        self._cookies = cookies
        self.pages = [FakePage(u) for u in urls]
        self.request = FakeRequest(routes)

    def cookies(self):
        return self._cookies


class CollectLoginTest(unittest.TestCase):
    cookies = [
        cookie("csrftoken", "c1", "scut.yuketang.cn"),
        cookie("sessionid", "s1", "scut.yuketang.cn"),
        cookie("university_id", "3078", "scut.yuketang.cn"),
    ]

    def test_logged_in(self):
        ctx = FakeContext(self.cookies, ["https://scut.yuketang.cn/pro/courselist"], {
            "https://scut.yuketang.cn/edu_admin/check_user_session/": FakeResponse(200, {"data": {"user_id": 1}}),
            "https://scut.yuketang.cn/mooc-api/v1/lms/user/user-courses/":
                FakeResponse(200, {"data": {"product_list": [{}, {}]}}),
        })
        values, count = lh.collect_login(ctx)
        self.assertEqual(values["url_root"], "https://scut.yuketang.cn/")
        self.assertEqual(values["university_id"], "3078")
        self.assertEqual(values["raw_cookie"], "")
        self.assertEqual(count, 2)

    def test_not_logged_in_yet(self):
        ctx = FakeContext(self.cookies[:1], ["https://scut.yuketang.cn/"], {})
        self.assertIsNone(lh.collect_login(ctx))
        self.assertEqual(ctx.request.calls, [])

    def test_session_rejected(self):
        ctx = FakeContext(self.cookies, ["https://scut.yuketang.cn/"], {
            "https://scut.yuketang.cn/edu_admin/check_user_session/": FakeResponse(302, ""),
        })
        self.assertIsNone(lh.collect_login(ctx))

    def test_university_id_from_session_payload(self):
        ctx = FakeContext(self.cookies[:2], ["https://scut.yuketang.cn/"], {
            "https://scut.yuketang.cn/edu_admin/check_user_session/":
                FakeResponse(200, {"data": {"user_id": 1, "university_id": 3078}}),
        })
        values, _ = lh.collect_login(ctx)
        self.assertEqual(values["university_id"], "3078")

    def test_waits_when_university_id_unknown(self):
        ctx = FakeContext(self.cookies[:2], ["https://scut.yuketang.cn/"], {
            "https://scut.yuketang.cn/edu_admin/check_user_session/": FakeResponse(200, {"data": {"user_id": 1}}),
        })
        self.assertIsNone(lh.collect_login(ctx))


class VideoHelperAuthTest(unittest.TestCase):
    def setUp(self):
        self.saved = {n: getattr(vh, n) for n in ("url_root", "csrftoken", "sessionid", "university_id", "raw_cookie")}

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(vh, name, value)
        vh.apply_auth_config()

    def test_missing_and_apply(self):
        vh.url_root, vh.csrftoken, vh.sessionid, vh.university_id, vh.raw_cookie = "", "", "", "", ""
        vh.apply_auth_config()
        self.assertEqual(vh.missing_auth_config(), ["url_root", "csrftoken", "sessionid", "university_id"])
        vh.url_root = "https://scut.yuketang.cn"
        vh.raw_cookie = "Cookie: csrftoken=c; sessionid=s; university_id=9"
        vh.apply_auth_config()
        self.assertEqual(vh.missing_auth_config(), [])
        self.assertEqual(vh.url_root, "https://scut.yuketang.cn/")
        self.assertIn("sessionid=s", vh.headers["Cookie"])
        self.assertEqual(vh.headers["x-csrftoken"], "c")

    def test_auto_login_updates_globals(self):
        vh.url_root, vh.csrftoken, vh.sessionid, vh.university_id, vh.raw_cookie = "", "", "", "", "csrftoken=old"
        values = {"url_root": "https://scut.yuketang.cn/", "csrftoken": "c", "sessionid": "s",
                  "university_id": "3078", "raw_cookie": ""}
        with mock.patch.object(lh, "interactive_login", return_value=values):
            self.assertTrue(vh.auto_login())
        self.assertEqual(vh.missing_auth_config(), [])
        self.assertEqual(vh.headers["university-id"], "3078")
        self.assertIn("sessionid=s", vh.headers["Cookie"])

    def test_auto_login_failure_returns_false(self):
        with mock.patch.object(lh, "interactive_login", side_effect=lh.LoginUnavailable("x")):
            self.assertFalse(vh.auto_login())


if __name__ == "__main__":
    unittest.main()
