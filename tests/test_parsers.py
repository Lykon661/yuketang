# -*- coding: utf-8 -*-
"""纯解析函数的单元测试，不发任何网络请求。

运行：python -m unittest discover -s tests
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import videoHelper as vh  # noqa: E402


def make_choice_problem(option_count=4, problem_type=None):
    problem = {
        "problem_id": 1,
        "content": "题干",
        "options": [{"key": chr(65 + i), "value": "选项内容" + str(i)} for i in range(option_count)],
    }
    if problem_type is not None:
        problem["ProblemType"] = problem_type
    return problem


class ExtractAnswerLabelsTest(unittest.TestCase):
    def test_plain_letters(self):
        self.assertEqual(vh.extract_answer_labels("ACD"), ["A", "C", "D"])
        self.assertEqual(vh.extract_answer_labels("A、C、D"), ["A", "C", "D"])
        self.assertEqual(vh.extract_answer_labels("选B"), ["B"])
        self.assertEqual(vh.extract_answer_labels("答案为C"), ["C"])

    def test_leading_letters_with_explanation(self):
        self.assertEqual(vh.extract_answer_labels("B（A项错误）"), ["B"])
        self.assertEqual(vh.extract_answer_labels("ACD. 理由如下"), ["A", "C", "D"])
        self.assertEqual(vh.extract_answer_labels("C，因为A不对"), ["C"])

    def test_does_not_pick_letters_from_words(self):
        self.assertEqual(vh.extract_answer_labels("A DNA复制"), ["A"])
        self.assertEqual(vh.extract_answer_labels("B. Python 是解释型语言"), ["B"])

    def test_no_letters(self):
        self.assertEqual(vh.extract_answer_labels("不确定"), [])
        self.assertEqual(vh.extract_answer_labels("对"), [])
        self.assertEqual(vh.extract_answer_labels(""), [])


class ParseTrueFalseTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual(vh.parse_true_false_answer("对"), "true")
        self.assertEqual(vh.parse_true_false_answer("正确"), "true")
        self.assertEqual(vh.parse_true_false_answer("没错"), "true")
        self.assertEqual(vh.parse_true_false_answer("错"), "false")
        self.assertEqual(vh.parse_true_false_answer("不正确"), "false")
        self.assertEqual(vh.parse_true_false_answer("×"), "false")
        self.assertEqual(vh.parse_true_false_answer("✔️"), "true")
        self.assertEqual(vh.parse_true_false_answer("&radic;"), "true")
        self.assertEqual(vh.parse_true_false_answer("❌"), "false")
        self.assertEqual(vh.parse_true_false_answer("&times;"), "false")
        self.assertIsNone(vh.parse_true_false_answer("不确定的内容xyz"))


class MatchAnswerToOptionsTest(unittest.TestCase):
    def labels(self, matched):
        return [item["label"] for item in matched]

    def test_single_choice_rejects_multiple_letters(self):
        problem = make_choice_problem(problem_type=1)
        with mock.patch("builtins.print"):
            self.assertEqual(vh.match_answer_to_options(problem, "AB"), [])
        self.assertEqual(self.labels(vh.match_answer_to_options(problem, "B（A项错误）")), ["B"])

    def test_multiple_choice(self):
        problem = make_choice_problem(problem_type=2)
        self.assertEqual(self.labels(vh.match_answer_to_options(problem, "A、C")), ["A", "C"])

    def test_unknown_letter_is_rejected(self):
        problem = make_choice_problem(option_count=3, problem_type=1)
        self.assertEqual(vh.match_answer_to_options(problem, "E"), [])

    def test_true_false_keys(self):
        problem = {"problem_id": 2, "options": [{"key": "true", "value": ""}, {"key": "false", "value": ""}]}
        matched = vh.match_answer_to_options(problem, "错")
        self.assertEqual([m["submit_value"] for m in matched], ["false"])

    def test_true_false_symbol_options(self):
        # 判断题选项是 A/B，显示为勾和叉（含 HTML 实体、emoji 写法）
        for true_text, false_text in (("√", "×"), ("✓", "✗"), ("&radic;", "&times;"),
                                      ("✔️", "❌"), ("<span>✅</span>", "✖"), ("对", "错")):
            problem = {"problem_id": 4, "options": [
                {"key": "A", "value": true_text}, {"key": "B", "value": false_text}]}
            for answer, expected in (("A", "A"), ("答案是B", "B"), ("√", "A"), ("×", "B"),
                                     ("正确", "A"), ("错误", "B"), ("true", "A"), ("False", "B")):
                with self.subTest(options=(true_text, false_text), answer=answer):
                    self.assertEqual(self.labels(vh.match_answer_to_options(problem, answer)), [expected])
            self.assertEqual(vh.match_answer_to_options(problem, "不确定"), [])

    def test_text_fallback_requires_unique_match(self):
        problem = {
            "problem_id": 3,
            "ProblemType": 1,
            "options": [
                {"key": "A", "value": "北京"},
                {"key": "B", "value": "北京市"},
                {"key": "C", "value": "上海"},
            ],
        }
        # "北京" 同时命中 A、B，拿不准就不提交
        self.assertEqual(vh.match_answer_to_options(problem, "北京"), [])
        self.assertEqual(self.labels(vh.match_answer_to_options(problem, "上海")), ["C"])


class DetectProblemKindTest(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(vh.detect_problem_kind({"ProblemType": 1}), "single")
        self.assertEqual(vh.detect_problem_kind({"Type": "MultipleChoice"}), "multiple")
        self.assertEqual(vh.detect_problem_kind({"content": {"TypeText": "判断题"}}), "judge")
        self.assertIsNone(vh.detect_problem_kind({"problem_id": 1}))


class HomeworkAnswerTest(unittest.TestCase):
    options = [{"key": "A"}, {"key": "B"}, {"key": "C"}, {"key": "D"}]

    def test_single(self):
        self.assertEqual(vh.build_homework_answer(1, self.options, "建议答案：B\n解析：..."), ["B"])
        self.assertIsNone(vh.build_homework_answer(1, self.options, "建议答案：AB"))

    def test_multiple(self):
        self.assertEqual(vh.build_homework_answer(2, self.options, "建议答案：A DNA复制"), ["A"])
        self.assertEqual(vh.build_homework_answer(2, self.options, "建议答案：ACD"), ["A", "C", "D"])

    def test_judge(self):
        self.assertEqual(vh.build_homework_answer(6, [], "建议答案：错"), ["false"])

    def test_vote_fallback(self):
        self.assertEqual(vh.build_homework_answer(3, self.options, "建议答案：不确定"), ["A"])


class AiHelpersTest(unittest.TestCase):
    def test_normalize_ai_answer_text(self):
        self.assertEqual(
            vh.normalize_ai_answer_text("答案：B 考点：x 解析：y"),
            "建议答案：B\n考点：x\n解析：y",
        )
        self.assertEqual(vh.normalize_ai_answer_text("建议答案：A"), "建议答案：A")

    def test_request_url(self):
        cases = {
            "https://api.deepseek.com/v1": "https://api.deepseek.com/v1/chat/completions",
            "https://api.deepseek.com/v1/chat/completions": "https://api.deepseek.com/v1/chat/completions",
            "https://api.minimaxi.com/v1": "https://api.minimaxi.com/v1/text/chatcompletion_v2",
            "https://api.minimaxi.com/v1/text/chatcompletion_v2": "https://api.minimaxi.com/v1/text/chatcompletion_v2",
        }
        for raw, expected in cases.items():
            with mock.patch.object(vh, "study_helper_api_url", raw):
                self.assertEqual(vh.build_study_helper_request_url(), expected)


class DiscussionTest(unittest.TestCase):
    def test_comment_author_ids(self):
        self.assertEqual(vh.comment_author_ids({"user_id": 42}), {"42"})
        self.assertEqual(vh.comment_author_ids({"user": {"user_id": "7"}}), {"7"})

    def test_iter_comments(self):
        payload = {"data": {"new_comment_list": {"results": [{"content": {"text": "hi"}, "user_id": 1}]}}}
        comments = list(vh.iter_discussion_comments(payload))
        self.assertEqual(len(comments), 1)
        self.assertEqual(vh.extract_comment_text(comments[0]), "hi")


class LoginCheckTest(unittest.TestCase):
    def test_login_redirect_raises(self):
        response = mock.Mock(status_code=200, history=[object()], url="https://x.yuketang.cn/web/login")
        with mock.patch.object(vh, "url_root", "https://x.yuketang.cn/"):
            with self.assertRaises(vh.LoginExpiredError):
                vh.check_login_response("https://x.yuketang.cn/api", response)

    def test_other_domain_ignored(self):
        response = mock.Mock(status_code=401, history=[], url="https://exam.example.com/")
        with mock.patch.object(vh, "url_root", "https://x.yuketang.cn/"):
            vh.check_login_response("https://exam.example.com/api", response)


class ThrottleRetryTest(unittest.TestCase):
    def test_429_is_counted_and_retried_with_longer_wait(self):
        ok = mock.Mock(status_code=200, history=[], url="https://example.com/a", headers={})
        limited = mock.Mock(status_code=429, history=[], url="https://example.com/a", headers={})
        before = vh.throttled_count
        with mock.patch.object(vh.http, "request", side_effect=[limited, ok]),                 mock.patch.object(vh.time, "sleep") as sleep:
            response = vh.request_with_retry("GET", "https://example.com/a")
        self.assertIs(response, ok)
        self.assertEqual(vh.throttled_count, before + 1)
        sleep.assert_called_once_with(5.0)


if __name__ == "__main__":
    unittest.main()
