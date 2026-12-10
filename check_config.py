# -*- coding: utf-8 -*-
"""部署自检：验证 url_root 和登录态是否有效，不进入刷课流程。

用法：双击 check.bat，或在项目目录执行
    .venv\\Scripts\\python.exe check_config.py
"""
import json
import sys

import requests

import videoHelper as vh

TIMEOUT = getattr(vh, "request_timeout", 15)
OK = "[OK]  "
BAD = "[失败]"
WARN = "[注意]"


def mask(value):
    value = str(value or "").strip()
    if not value:
        return "(空)"
    if len(value) <= 10:
        return value[:3] + "***"
    return value[:6] + "..." + value[-4:]


def section(title):
    print("\n" + "-" * 62)
    print(title)
    print("-" * 62)


failures = []

if vh.missing_auth_config() and vh.auto_login_enabled:
    print("还没有雨课堂登录信息（缺 " + "、".join(vh.missing_auth_config()) + "），先打开浏览器登录一次。")
    vh.auto_login()

section("1 / 3  基础配置")
root = str(vh.url_root or "").strip()
print("  url_root      =", root or "(空)")

if not root:
    print("  " + BAD + " 为空，必须填你雨课堂的域名，例如 https://scut.yuketang.cn/")
    failures.append("url_root 为空")
elif not root.startswith(("http://", "https://")):
    print("  " + BAD + " 必须以 http:// 或 https:// 开头")
    failures.append("url_root 缺协议头")
elif not root.endswith("/"):
    print("  " + WARN + " 结尾缺少 /，已自动补上")
    vh.url_root = root + "/"
    root = vh.url_root
else:
    print("  " + OK + "格式正常")

for name in ("csrftoken", "sessionid", "university_id"):
    print("  %-13s = %s" % (name, mask(getattr(vh, name, ""))))

missing = [n for n in ("csrftoken", "sessionid", "university_id")
           if not str(getattr(vh, n, "")).strip()]
if missing:
    print("  " + BAD + " 还没填：" + "、".join(missing))
    failures.append("cookie 缺失")

if failures:
    section("结论")
    print("  配置不完整。双击 login.bat 扫码登录，脚本会自动填好这几项。")
    print("  也可以手动填：只填 raw_cookie 一行即可")
    print("          （把整条 Cookie 请求头粘进去，脚本自动拆出三项）。")
    sys.exit(1)

section("2 / 3  登录态检查")
url = root + "edu_admin/check_user_session/"
print("  GET " + url)
try:
    resp = requests.get(url, headers=vh.headers, timeout=TIMEOUT, allow_redirects=False)
except Exception as exc:
    print("  " + BAD + " 请求发不出去：" + exc.__class__.__name__)
    print("       " + str(exc)[:300])
    print("       多半是 url_root 写错了（域名不存在 / 少了 https://）或网络不通。")
    sys.exit(1)

print("  HTTP " + str(resp.status_code))

if resp.status_code in (301, 302, 303, 307, 308):
    print("  " + BAD + " 被重定向到：" + str(resp.headers.get("Location"))[:200])
    print("       这是典型的「登录态已失效」。双击 login.bat 重新登录即可自动更新 cookie。")
    failures.append("登录态失效")
elif resp.status_code in (401, 403, 419):
    print("  " + BAD + " 被拒绝。" + " 403/419 一般是 csrftoken 不对或域名不对。")
    failures.append("鉴权被拒绝")
elif resp.status_code == 200:
    body = resp.text or ""
    if "user_id" in body:
        print("  " + OK + "登录态有效，返回里拿到 user_id")
    elif "login" in body.lower() or "登录" in body:
        print("  " + BAD + " 返回的是登录页 HTML，登录态无效。")
        failures.append("返回登录页")
    else:
        print("  " + WARN + " 状态码 200 但没看到 user_id，原文前 200 字：")
        print("       " + body[:200].replace("\n", " "))
        failures.append("返回内容不符合预期")
else:
    print("  " + BAD + " 非预期状态码，原文前 200 字：")
    print("       " + (resp.text or "")[:200].replace("\n", " "))
    failures.append("非预期状态码")

if failures:
    section("结论")
    print("  登录态不可用，先修上面的问题（cookie 过期就双击 login.bat 重新登录）。")
    sys.exit(1)

section("3 / 3  课程列表检查")
url = (root + "mooc-api/v1/lms/user/user-courses/?status=1&page=1&no_page=1"
       "&term=latest&uv_id=" + str(vh.university_id))
print("  GET " + url)
try:
    resp = requests.get(url, headers=vh.headers, timeout=TIMEOUT)
    data = json.loads(resp.text)
except Exception as exc:
    print("  " + BAD + " 请求或解析失败：" + exc.__class__.__name__ + " " + str(exc)[:200])
    print("       如果上面登录态检查是通过的，这里失败通常是 university_id 填错了。")
    sys.exit(1)

products = (data.get("data") or {}).get("product_list") or []
if not products:
    print("  " + BAD + " 拿到 0 门课程。university_id = " + str(vh.university_id))
    print("       检查 university_id 是否填的是学校 ID（纯数字），不要填成学号。")
    print("       返回原文前 300 字：" + resp.text[:300].replace("\n", " "))
    sys.exit(1)

print("  " + OK + "拿到 %d 门课程，脚本能正常工作：" % len(products))
for idx, course in enumerate(products, 1):
    print("       %d. %s" % (idx, course.get("course_name")))

section("结论")
print("  配置全部通过。双击 run.bat 即可开始，按提示输入课程编号（0 = 全部课程）。")
sys.exit(0)
