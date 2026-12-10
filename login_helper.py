# -*- coding: utf-8 -*-
"""浏览器登录雨课堂，自动把域名和 cookie 写进 config_local.py。

流程：打开一个浏览器窗口 → 你在里面正常登录雨课堂（扫码即可）→
脚本读出当前域名和 csrftoken / sessionid / university_id → 写进 config_local.py。
config_local.py 里其他内容（AI 配置等）原样保留。

这里的纯函数（域名规范化、挑 cookie、改写配置文本）不依赖浏览器，单测直接覆盖。
"""
import json
import os
import re
import time
from urllib.parse import urlparse

try:
    from playwright.sync_api import sync_playwright
except Exception:
    sync_playwright = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config_local.py")
EXAMPLE_FILE = os.path.join(BASE_DIR, "config_local.example.py")
# 登录用的独立浏览器资料目录（不碰你平时的浏览器），下次失效时常常不用再扫码
PROFILE_DIR = os.path.join(BASE_DIR, "browser_profile")
DEFAULT_START_URL = "https://www.yuketang.cn/"
LOGIN_TIMEOUT_SECONDS = 300
POLL_SECONDS = 2.0

COOKIE_NAMES = ("csrftoken", "sessionid", "university_id")


class LoginUnavailable(Exception):
    """没法自动登录（没装 playwright / 找不到浏览器 / 超时 / 窗口被关掉）。"""


# ---------------------------------------------------------------- 纯函数

def normalize_url_root(text):
    """把用户输入的学校域名规范成 https://xxx.yuketang.cn/ 这种形式。

    支持：scut / scut.yuketang.cn / https://scut.yuketang.cn/pro/courselist 等，空输入返回 ""。
    """
    text = str(text or "").strip().strip("'\"")
    if not text:
        return ""
    if "://" not in text:
        if "." not in text and "/" not in text:
            text = text + ".yuketang.cn"
        text = "https://" + text
    parsed = urlparse(text)
    if not parsed.netloc:
        return ""
    return (parsed.scheme or "https") + "://" + parsed.netloc.lower() + "/"


def host_of(url):
    return (urlparse(str(url or "")).hostname or "").lower()


def is_yuketang_host(host):
    host = str(host or "").lower()
    return host == "yuketang.cn" or host.endswith(".yuketang.cn")


def cookie_applies_to_host(cookie_domain, host):
    domain = str(cookie_domain or "").lower().lstrip(".")
    host = str(host or "").lower()
    return bool(domain) and (host == domain or host.endswith("." + domain))


def pick_login_cookies(cookies, host):
    """从浏览器 cookie 列表里挑出对 host 生效的三项；同名时取域名最具体的那条。"""
    picked = {}
    best_len = {}
    for cookie in cookies or []:
        name = str(cookie.get("name", "")).lower()
        if name not in COOKIE_NAMES:
            continue
        domain = cookie.get("domain", "")
        if not cookie_applies_to_host(domain, host):
            continue
        value = str(cookie.get("value", "")).strip()
        if not value:
            continue
        length = len(str(domain).lstrip("."))
        if length >= best_len.get(name, -1):
            picked[name] = value
            best_len[name] = length
    return picked


def candidate_hosts(page_urls, cookies, preferred_host=""):
    """可能是“学校雨课堂域名”的候选：已配置的域名 > 当前打开的页面 > 带 sessionid 的 cookie 域名。"""
    hosts = []

    def add(host):
        host = str(host or "").lower().lstrip(".")
        if host and host not in hosts:
            hosts.append(host)

    add(preferred_host)
    for url in page_urls or []:
        host = host_of(url)
        if is_yuketang_host(host):
            add(host)
    for cookie in cookies or []:
        domain = str(cookie.get("domain", ""))
        if (str(cookie.get("name", "")).lower() == "sessionid"
                and not domain.startswith(".") and is_yuketang_host(domain)):
            add(domain)
    return hosts


def find_value_by_keys(node, keys, depth=0):
    """在 JSON 里递归找第一个非空的 keys 字段（用于从接口返回里补 university_id）。"""
    if depth > 6:
        return ""
    if isinstance(node, dict):
        for key in keys:
            value = node.get(key)
            if isinstance(value, (int, str)) and str(value).strip() and str(value).strip() != "0":
                return str(value).strip()
        children = node.values()
    elif isinstance(node, list):
        children = node
    else:
        return ""
    for child in children:
        found = find_value_by_keys(child, keys, depth + 1)
        if found:
            return found
    return ""


_SIMPLE_STRING = r'''(?:"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')'''


def python_literal(value):
    # json 字符串转义在 Python 里同样合法，且保留中文
    return json.dumps(str(value), ensure_ascii=False)


def update_config_text(text, values):
    """在 config_local.py 文本里更新/追加 `name = "value"`，其他内容原样保留。

    只改写单行字符串赋值；遇到多行字符串等复杂写法不去动它，而是在文件末尾追加一行覆盖
    （Python 里后面的赋值生效）。
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    appended = []
    for name, value in values.items():
        line = name + " = " + python_literal(value)
        simple = re.compile(r"^" + re.escape(name) + r"\s*=\s*" + _SIMPLE_STRING + r"[ \t]*(#[^\r\n]*)?$", re.M)
        any_assign = re.compile(r"^" + re.escape(name) + r"\s*=", re.M)
        text, replaced = simple.subn(lambda m: line, text)
        if replaced == 0 or len(any_assign.findall(text)) > replaced:
            appended.append(line)
    if appended:
        if text and not text.endswith(("\n", "\r")):
            text += newline
        text += newline + "# ===== 自动登录写入（login.bat / 首次运行）=====" + newline
        text += newline.join(appended) + newline
    return text


def write_config_values(values, config_path=CONFIG_FILE, example_path=EXAMPLE_FILE):
    """把 values 写进 config_local.py；文件不存在时以 config_local.example.py 为底稿新建。"""
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
    elif os.path.exists(example_path):
        with open(example_path, "r", encoding="utf-8-sig", newline="") as f:
            text = f.read()
    else:
        text = "# -*- coding: utf-8 -*-\n# 本地私有配置（已被 .gitignore 忽略）\n"
    text = update_config_text(text, values)
    tmp_path = config_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp_path, config_path)
    return config_path


def build_login_values(host, cookies):
    picked = pick_login_cookies(cookies, host)
    return {
        "url_root": "https://" + host + "/",
        "csrftoken": picked.get("csrftoken", ""),
        "sessionid": picked.get("sessionid", ""),
        "university_id": picked.get("university_id", ""),
        # raw_cookie 会覆盖上面三项，自动登录后清空，避免旧值把新 cookie 盖掉
        "raw_cookie": "",
    }


# ---------------------------------------------------------------- 浏览器部分

def collect_login(context, preferred_host=""):
    """看一眼浏览器当前状态；已登录且能拿全配置就返回 (values, course_count)，否则返回 None。"""
    cookies = context.cookies()
    page_urls = [page.url for page in context.pages]
    for host in candidate_hosts(page_urls, cookies, preferred_host):
        values = build_login_values(host, cookies)
        if not (values["csrftoken"] and values["sessionid"]):
            continue
        root = values["url_root"]
        try:
            resp = context.request.get(root + "edu_admin/check_user_session/", max_redirects=0)
            body = resp.text() if resp.status == 200 else ""
        except Exception:
            continue
        if '"user_id"' not in body:
            continue
        if not values["university_id"]:
            try:
                values["university_id"] = find_value_by_keys(json.loads(body), ("university_id", "uv_id"))
            except Exception:
                pass
        if not values["university_id"]:
            continue
        course_count = count_courses(context, values)
        return values, course_count
    return None


def count_courses(context, values):
    url = (values["url_root"] + "mooc-api/v1/lms/user/user-courses/?status=1&page=1&no_page=1"
           "&term=latest&uv_id=" + values["university_id"])
    try:
        resp = context.request.get(url, headers={
            "x-csrftoken": values["csrftoken"],
            "university-id": values["university_id"],
            "xtbz": "cloud",
        })
        data = json.loads(resp.text())
        return len((data.get("data") or {}).get("product_list") or [])
    except Exception:
        return -1


def launch_login_context(playwright):
    """和考试功能一样：Playwright 自带 Chromium → 系统 Edge → Chrome，依次尝试。"""
    errors = []
    for channel in (None, "msedge", "chrome"):
        profile = os.path.join(PROFILE_DIR, channel or "chromium")
        kwargs = {"headless": False, "no_viewport": True}
        if channel:
            kwargs["channel"] = channel
        try:
            os.makedirs(profile, exist_ok=True)
            return playwright.chromium.launch_persistent_context(profile, **kwargs)
        except Exception as e:
            errors.append((channel or "chromium") + ": " + str(e).strip().splitlines()[0][:200])
    raise LoginUnavailable("找不到可用的浏览器（Chromium / Edge / Chrome 都启动失败）。详情：" + " | ".join(errors))


def login_with_browser(url_root="", timeout_seconds=LOGIN_TIMEOUT_SECONDS):
    """打开浏览器等你登录，成功后返回 (values, course_count)。"""
    if sync_playwright is None:
        raise LoginUnavailable("没装 playwright（pip install playwright），无法自动登录")
    url_root = normalize_url_root(url_root)
    preferred_host = host_of(url_root)
    start_url = url_root or DEFAULT_START_URL
    with sync_playwright() as playwright:
        context = launch_login_context(playwright)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto(start_url, wait_until="domcontentloaded", timeout=30000)
            except Exception as e:
                print("[登录] 打开 " + start_url + " 失败：" + str(e).splitlines()[0][:150])
                print("[登录] 可以在浏览器地址栏手动输入你学校的雨课堂网址。")
            print("[登录] 已打开浏览器，请在里面登录雨课堂（扫码即可），进到「我的课程」页面。")
            print("[登录] 登录成功后脚本会自动读取配置，不用关浏览器，最多等 " + str(timeout_seconds // 60) + " 分钟。")
            deadline = time.time() + timeout_seconds
            while time.time() < deadline:
                try:
                    result = collect_login(context, preferred_host)
                except Exception as e:
                    raise LoginUnavailable("浏览器已关闭，登录取消（" + str(e).splitlines()[0][:100] + "）")
                if result:
                    return result
                time.sleep(POLL_SECONDS)
            raise LoginUnavailable("等待登录超时")
        finally:
            try:
                context.close()
            except Exception:
                pass


# ---------------------------------------------------------------- 交互入口

def ask(prompt, secret=False):
    try:
        if secret:
            import getpass
            return getpass.getpass(prompt).strip()
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return ""


def interactive_login(current_url_root="", config_path=CONFIG_FILE):
    """命令行入口：必要时问学校域名 → 浏览器登录 → 写配置。返回写入的 values。"""
    if sync_playwright is None:
        raise LoginUnavailable("没装 playwright（pip install playwright），无法自动登录")
    url_root = normalize_url_root(current_url_root)
    if not url_root:
        typed = ask("请输入你学校雨课堂的网址（例如 scut 或 https://scut.yuketang.cn/），"
                    "不知道就直接回车，登录后自动识别：")
        url_root = normalize_url_root(typed)
    values, course_count = login_with_browser(url_root)
    write_config_values(values, config_path=config_path)
    print("[登录] 已写入 " + os.path.basename(config_path) + "：url_root = " + values["url_root"]
          + "，university_id = " + values["university_id"])
    if course_count == 0:
        print("[注意] 这个域名下没找到课程。如果你学校用的是单独的域名（如 https://scut.yuketang.cn/），"
              "请运行 login.bat 并输入学校域名重新登录。")
    elif course_count > 0:
        print("[登录] 找到 " + str(course_count) + " 门课程。")
    return values


def prompt_ai_config(config_path=CONFIG_FILE):
    """可选：引导填写 AI 接口（考试/作业/讨论区自动作答要用）。直接回车跳过，返回写入的 values。"""
    print("\n[AI 配置] 考试、作业、讨论区的自动作答需要一个 OpenAI 兼容的 AI 接口；只刷视频可以跳过。")
    api_url = ask("AI 接口地址（例如 https://api.deepseek.com/v1），直接回车跳过：")
    if not api_url:
        print("[AI 配置] 已跳过，之后可以在 config_local.py 里补填 study_helper_api_url / _key / _model。")
        return {}
    api_key = ask("API Key（输入时不显示）：", secret=True)
    model = ask("模型名（按你的 AI 服务商文档填写）：")
    values = {"study_helper_api_url": api_url, "study_helper_api_key": api_key, "study_helper_model": model}
    write_config_values(values, config_path=config_path)
    print("[AI 配置] 已写入 config_local.py。")
    return values
