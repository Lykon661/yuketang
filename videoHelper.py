# -*- coding: utf-8 -*-
# version 5
import random
import time
import requests
import re
import json
import base64
import html
from urllib.parse import urlparse

try:
    import tkinter as tk
except Exception:
    tk = None

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
except Exception:
    sync_playwright = None
    PlaywrightTimeoutError = Exception

# 以下的csrftoken和sessionid需要改成自己登录后的cookie中对应的字段！！！！而且脚本需在登录雨课堂状态下使用
# 登录上雨课堂，然后按F12-->选Application-->找到雨课堂的cookies，寻找csrftoken、sessionid、university_id字段，并复制到下面两行即可
csrftoken = ""  # 需改成自己的
sessionid = ""  # 需改成自己的
university_id = ""  # 需改成自己的
url_root = ""  # 按需修改域名 example:https://*****.yuketang.cn/
raw_cookie = ""  # 可选：找不到上面三项时，把整条 Cookie 请求头粘到这里，脚本自动解析
auto_login_enabled = True  # 上面几项为空或登录失效时，自动打开浏览器让你登录并写回 config_local.py
learning_rate = 30  # fast 模式下每次心跳推进的秒数；服务端单次最多只认 50
video_auto_watch_enabled = True
# 视频刷课模式：
#   "fast"     每 video_fast_interval 秒推进 learning_rate 秒（默认 3 秒推进 30 秒，约 10 倍速）。
#              间隔太短服务器会频繁返回 429；遇到 429 会自动拉长间隔。
#   "realtime" 按真实时间推进：每 video_heartbeat_interval 秒发一次心跳，推进 interval × video_realtime_speed 秒。
#              和真人开倍速看一样慢，但观看时长与真实耗时一致。
video_watch_mode = "fast"
video_realtime_speed = 2.0  # realtime 模式的播放倍速（网页播放器最高 2 倍）
video_heartbeat_interval = 5  # realtime 模式的心跳间隔（秒）
video_fast_interval = 3.0  # fast 模式的心跳间隔（秒），低于 1 秒很容易触发 429
request_timeout = 15
# 请求使用的浏览器 UA，建议换成你自己浏览器的（F12 -> Console 输入 navigator.userAgent）
user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"

# discussion helper config
discussion_helper_enabled = True
discussion_send_enabled = True
discussion_debug_enabled = False
discussion_ai_reply_enabled = True  # 用 AI 根据讨论题写原创回复（需要配置 AI）
discussion_copy_fallback_enabled = False  # AI 不可用时是否退回"照抄第一条评论"（容易被查重，默认关闭）
discussion_record_file = "discussion_posted.json"  # 本地记录已发过的讨论，重跑不会重复发
discussion_fetch_path = "v/discussion/v2/unit/discussion/?date={date}&term=latest&classroom_id={classroom_id}&sku_id={sku_id}&leaf_id={discussion_id}&topic_type=4&channel=xt"
discussion_comment_list_path = "v/discussion/v2/comment/list/{topic_id}/?_date={date}&term=latest&offset=0&limit=10&web=web"
discussion_post_path = "v/discussion/v2/comment/?term=latest&uv_id={uv_id}"

# exam helper config
exam_helper_enabled = True
exam_fetch_debug_enabled = False
exam_ai_helper_enabled = True
exam_auto_submit_enabled = True
exam_browser_auto_context_enabled = True
exam_browser_headless = False
exam_browser_timeout_ms = 15000
exam_browser_action_timeout_ms = 5000
exam_browser_max_click_rounds = 4
exam_browser_debug_enabled = False
exam_auto_submit_paper_enabled = False  # 是否自动交卷（提交后不可修改，默认关闭）

# AI study helper config
study_helper_enabled = True
study_helper_debug_enabled = False
study_helper_api_url = ""
study_helper_api_key = ""  # 需改成自己的
study_helper_model = ""
study_helper_temperature = 0.2

# homework helper config（作业自动作答）
homework_helper_enabled = True
homework_ai_helper_enabled = True
homework_auto_submit_enabled = False  # 作业提交后不可撤回，默认只作答不提交；确认无误后再改为 True
homework_debug_enabled = False

# search helper config
search_helper_enabled = False  # 没有 Tavily key 就关掉，避免时效题走检索时报错
search_helper_api_url = ""#(建议使用https://api.tavily.com/search)
search_helper_api_key = ""  # 需改成自己的
search_helper_max_results = 5

# ---- 本地私有配置覆盖（可选，推荐）----
# 把 cookie / API Key 等凭证写到同目录的 config_local.py（该文件已被 .gitignore 忽略），
# 这样既能本地使用，又不会因为 git add -A 把凭证提交到公开仓库。
# 没有此文件时脚本照常运行，只是需要直接填写上面的配置项。
try:
    from config_local import *  # noqa: F401,F403
except ImportError:
    pass

def apply_auth_config():
    """根据 url_root / raw_cookie / csrftoken 等全局配置整理登录信息，并重建请求头。
    启动时调用一次；自动登录写入新 cookie 后再调用一次。"""
    global url_root, csrftoken, sessionid, university_id, headers

    # url_root 必须以 / 结尾，否则后面所有接口地址都会拼错
    url_root = str(url_root or "").strip()
    if url_root and not url_root.endswith("/"):
        url_root += "/"

    # ---- 备用方案：整条 Cookie 请求头 → 自动解析出 csrftoken / sessionid / university_id ----
    # 用法：F12 -> Network(网络) -> 刷新页面 -> 点任意一个 yuketang.cn 的请求
    #       -> Headers(标头) -> Request Headers -> 找到 Cookie，复制它后面整串
    #       -> 粘到上面 raw_cookie = "" 的引号里，形如：
    #       "csrftoken=xxx; sessionid=yyy; university_id=zzz; platform_id=3; ..."
    # 粘了 raw_cookie 之后，上面那三项会被自动覆盖，不用再手填。
    if str(raw_cookie or "").strip():
        _raw_cookie_text = raw_cookie.strip()
        if _raw_cookie_text.lower().startswith("cookie:"):
            _raw_cookie_text = _raw_cookie_text.split(":", 1)[1]
        _cookie_pairs = {}
        for _cookie_seg in _raw_cookie_text.replace("\r", " ").replace("\n", " ").split(";"):
            _cookie_seg = _cookie_seg.strip()
            if "=" in _cookie_seg:
                _cookie_key, _cookie_value = _cookie_seg.split("=", 1)
                _cookie_pairs[_cookie_key.strip().lower()] = _cookie_value.strip()
        csrftoken = _cookie_pairs.get("csrftoken") or csrftoken
        sessionid = _cookie_pairs.get("sessionid") or sessionid
        university_id = _cookie_pairs.get("university_id") or university_id
        _cookie_now = {"csrftoken": csrftoken, "sessionid": sessionid, "university_id": university_id}
        _cookie_missing = [_n for _n in ("csrftoken", "sessionid", "university_id") if not str(_cookie_now[_n]).strip()]
        if _cookie_missing:
            print("[配置提示] raw_cookie 里没解析出这几项：" + "、".join(_cookie_missing))
            print("[配置提示] 实际出现的 cookie 名：" + ("、".join(sorted(_cookie_pairs)) if _cookie_pairs else "（一个都没解析到）"))
            print("[配置提示] 如果列表里连 csrftoken / sessionid 都没有，说明你抓的那个请求不属于登录雨课堂的域，换个请求重新抓。")

    csrftoken = str(csrftoken or "").strip()
    sessionid = str(sessionid or "").strip()
    university_id = str(university_id or "").strip()
    headers = {
        'User-Agent': user_agent,
        'Content-Type': 'application/json',
        'Cookie': 'csrftoken=' + csrftoken + '; sessionid=' + sessionid + '; university_id=' + university_id + '; platform_id=3',
        'x-csrftoken': csrftoken,
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-origin',
        'university-id': university_id,
        'xtbz': 'cloud'
    }


headers = {}
apply_auth_config()


def missing_auth_config():
    """返回还没填的登录配置项名字列表（空列表 = 都填了）。"""
    values = {"url_root": url_root, "csrftoken": csrftoken, "sessionid": sessionid, "university_id": university_id}
    return [name for name, value in values.items() if not str(value or "").strip()]


def auto_login(ask_ai=False):
    """打开浏览器让用户登录雨课堂，自动把域名和 cookie 写进 config_local.py 并立即生效。
    成功返回 True；关闭了自动登录、没装 playwright、找不到浏览器或超时都返回 False。"""
    global url_root, csrftoken, sessionid, university_id, raw_cookie
    global study_helper_api_url, study_helper_api_key, study_helper_model
    if not auto_login_enabled:
        return False
    try:
        import login_helper
        values = login_helper.interactive_login(url_root)
    except Exception as e:
        print("[自动登录] 没成功：" + str(e))
        return False
    url_root = values["url_root"]
    csrftoken = values["csrftoken"]
    sessionid = values["sessionid"]
    university_id = values["university_id"]
    raw_cookie = ""
    apply_auth_config()
    if ask_ai and not str(study_helper_api_key or "").strip():
        ai_values = login_helper.prompt_ai_config()
        study_helper_api_url = ai_values.get("study_helper_api_url", study_helper_api_url)
        study_helper_api_key = ai_values.get("study_helper_api_key", study_helper_api_key)
        study_helper_model = ai_values.get("study_helper_model", study_helper_model)
    return True


MANUAL_LOGIN_HINT = ("也可以手动填写：浏览器登录雨课堂后按 F12 → Network → 任意请求的 Cookie 整条复制到 "
                     "config_local.py 的 raw_cookie，并填好 url_root。")


leaf_type = {
    "video": 0,
    "homework": 6,
    "exam": 5,
    "recommend": 3,
    "discussion": 4
}

# 复用连接（keep-alive），比每次新建连接快
http = requests.Session()

# 当前登录用户的 user_id，启动时获取，用于判断讨论区里哪条评论是自己发的
current_user_id = ""

RETRYABLE_STATUS = (429, 500, 502, 503, 504)
# 累计收到的 429 次数，刷视频时据此自动放慢心跳
throttled_count = 0


class LoginExpiredError(Exception):
    """雨课堂登录态失效（cookie 过期）。遇到它要整体停下，而不是逐个节点空转。"""


def check_login_response(url, response):
    if not url_root or not str(url).startswith(url_root):
        return
    redirected_to_login = bool(response.history) and "login" in str(response.url).lower()
    if response.status_code == 401 or redirected_to_login:
        raise LoginExpiredError("雨课堂登录态已失效（HTTP " + str(response.status_code) + "），请重新登录并更新 cookie")


def request_with_retry(method, url, retries=4, idempotent=None, **kwargs):
    """带重试的请求封装。
    - 连接失败（请求没发出去）：总是重试
    - 读超时 / 429 / 5xx：只对幂等请求重试。作业提交、考试作答、发帖这类不能重复的请求，
      超时后服务端可能已经处理过，重发会多消耗作答机会或重复发帖，所以直接报错。
    - 课程域名下返回 401 或被重定向到登录页：抛 LoginExpiredError
    """
    global throttled_count
    if idempotent is None:
        idempotent = method.upper() == "GET"
    kwargs.setdefault("timeout", request_timeout)
    last_error = None
    for attempt in range(1, retries + 1):
        wait = 2.0 * attempt
        try:
            response = http.request(method, url, **kwargs)
        except requests.exceptions.ConnectTimeout as e:
            last_error = e
        except requests.exceptions.ReadTimeout as e:
            if not idempotent:
                raise
            last_error = e
        except requests.exceptions.ConnectionError as e:
            if not idempotent:
                raise
            last_error = e
        else:
            if response.status_code == 429:
                throttled_count += 1
                wait = 5.0 * attempt  # 限流时退避更久：5 / 10 / 15 秒
            retryable = response.status_code == 429 or (idempotent and response.status_code in RETRYABLE_STATUS)
            if retryable and attempt < retries:
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    wait = min(float(retry_after), 60.0)
                print("[网络] " + method + " 返回 " + str(response.status_code) + "（第 " + str(attempt) + "/" + str(retries) + " 次），" + str(int(wait)) + " 秒后重试：" + url[:80])
                time.sleep(wait)
                continue
            check_login_response(url, response)
            return response
        if attempt >= retries:
            break
        print("[网络] " + method + " 请求失败（第 " + str(attempt) + "/" + str(retries) + " 次），" + str(int(wait)) + " 秒后重试：" + url[:80])
        time.sleep(wait)
    raise last_error



def normalize_text(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def parse_true_false_answer(answer_text):
    """把 AI 对判断题的回答解析为 "true" / "false"，无法判断时返回 None。
    先识别否定表述（不正确/不对/不是/错/否...），再识别肯定表述；
    "不错""没错"属于肯定，先替换掉，避免被"错"误判。"""
    # 选项可能带 HTML 实体（&radic; &times;）或 emoji 变体选择符（✔️），先还原
    text = strip_html_tags(html.unescape(str(answer_text or "")))
    text = text.replace("️", "").replace("︎", "").lower()
    text = text.replace("不错", "对").replace("没错", "对")
    if re.search(r"不正确|不对|不是|错|否|false|[×✗✘✕✖❌❎☒]", text):
        return "false"
    if re.search(r"正确|对|是|true|[√✓✔✅☑]", text):
        return "true"
    return None


def copy_to_clipboard(text):
    if not tk:
        return False
    try:
        root = tk.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        root.destroy()
        return True
    except Exception:
        return False


def build_study_helper_headers():
    return {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Connection": "close",
        "Authorization": "Bearer " + study_helper_api_key
    }


def build_study_helper_request_url():
    api_url = str(study_helper_api_url).strip()
    if not api_url:
        raise Exception("study_helper_api_url 为空，请先在脚本顶部填入 AI 接口地址")

    normalized_url = api_url.rstrip("/")
    lower_url = normalized_url.lower()
    if lower_url.endswith("/chat/completions") or lower_url.endswith("/chatcompletion_v2"):
        return normalized_url
    if re.search(r"/v\d+$", lower_url):
        # 只填到 /v1 时自动补全：MiniMax 用自己的路径，其他服务商用 OpenAI 兼容路径
        if "minimax" in urlparse(normalized_url).netloc.lower():
            return normalized_url + "/text/chatcompletion_v2"
        return normalized_url + "/chat/completions"
    return normalized_url


def is_search_worthy_question(question_text):
    text = normalize_text(strip_html_tags(question_text))
    keywords = (
        "最新", "近日", "今年", "本月", "本周", "目前", "截至", "近期",
        "2024", "2025", "2026", "2027", "时政", "政策", "会议", "通知", "发布",
        "印发", "提出", "科技成就", "中央一号文件", "工作报告", "政府工作报告",
        "总书记", "国务院", "党中央", "两会", "航天", "科技", "文件", "意见",
        "方案", "行动", "首次", "成功", "完成", "启动", "举行", "召开"
    )
    if any(keyword in text for keyword in keywords):
        return True
    if re.search(r"\b20\d{2}\b", text):
        return True
    if re.search(r"(?:\d{4}年\d{1,2}月|\d{1,2}月\d{1,2}日)", text):
        return True
    return False


def build_search_helper_headers():
    return {
        "Content-Type": "application/json"
    }


def extract_search_query(question_text):
    text = normalize_text(strip_html_tags(question_text))
    text = re.sub(r"第\d+题", " ", text)
    text = re.sub(r"题型：\S+", " ", text)
    text = re.sub(r"题干：", " ", text)
    text = re.sub(r"选项：.*", " ", text)
    text = re.sub(r"[A-H][\.、:].*?(?=(?:[A-H][\.、:]|$))", " ", text)
    text = re.sub(r"\(\s*\)", " ", text)
    text = re.sub(r"[“”\"'【】（）()、，,。；;：:!?？]+", " ", text)
    text = normalize_text(text)

    quoted_phrases = re.findall(r"(《[^》]{2,40}》|“[^”]{2,40}”|\"[^\"]{2,40}\")", strip_html_tags(question_text))
    date_phrases = re.findall(r"(20\d{2}年\d{1,2}月\d{1,2}日|20\d{2}年\d{1,2}月|20\d{2}年|\d{1,2}月\d{1,2}日)", text)
    keyword_phrases = re.findall(
        r"([^\s]{2,30}(?:会议|意见|通知|文件|方案|规划|报告|成就|行动|行动计划|工程|飞行|发射|启动|试验|试飞|政策))",
        text
    )

    stop_words = {
        "第1题", "第2题", "第3题", "第4题", "题型", "题干", "单选题", "多选题", "判断题",
        "下列", "以下", "关于", "说法", "正确", "错误", "包括", "的是", "属于", "不属于",
        "根据", "材料", "内容", "哪项", "哪一项", "表述", "问题"
    }
    tokens = []
    for token in text.split(" "):
        token = token.strip()
        if not token or token in stop_words:
            continue
        if len(token) == 1 and not re.search(r"\d", token):
            continue
        tokens.append(token)

    prioritized_parts = []
    prioritized_parts.extend(quoted_phrases[:2])
    prioritized_parts.extend(date_phrases[:2])
    prioritized_parts.extend(keyword_phrases[:4])
    prioritized_parts.extend(tokens[:10])

    deduped_parts = []
    for part in prioritized_parts:
        cleaned = normalize_text(part).strip("\"'")
        if not cleaned or cleaned in deduped_parts:
            continue
        deduped_parts.append(cleaned)

    query = " ".join(deduped_parts[:8]).strip()
    if not query:
        query = text[:120].strip()
    if re.search(r"\b20\d{2}\b", query) is None:
        matched_year = re.search(r"\b20\d{2}\b", text)
        if matched_year:
            query = matched_year.group(0) + " " + query
    return query[:140].strip()


def search_latest_context(question_text):
    if not search_helper_enabled:
        return ""
    if not search_helper_api_key.strip():
        return ""
    if not is_search_worthy_question(question_text):
        return ""

    payload = {
        "api_key": search_helper_api_key,
        "query": extract_search_query(question_text),
        "topic": "news",
        "max_results": search_helper_max_results,
        "search_depth": "advanced",
        "include_answer": False,
        "include_raw_content": False
    }
    response = request_with_retry(
        "POST", search_helper_api_url,
        retries=2,
        idempotent=True,
        headers=build_search_helper_headers(),
        json=payload,
        timeout=max(request_timeout, 30)
    )
    if not (200 <= response.status_code < 300):
        raise Exception("搜索请求失败: " + str(response.status_code) + " " + (response.text[:300] if response.text else ""))

    payload = json.loads(response.text)
    results = payload.get("results", []) if isinstance(payload, dict) else []
    lines = []
    for index, item in enumerate(results[:search_helper_max_results]):
        if not isinstance(item, dict):
            continue
        title = normalize_text(item.get("title", ""))
        content = normalize_text(item.get("content", ""))
        url = normalize_text(item.get("url", ""))
        published = normalize_text(item.get("published_date", ""))
        if not (title or content or url):
            continue
        line = "[" + str(index + 1) + "] "
        if title:
            line += title
        if published:
            line += " (" + published + ")"
        if content:
            line += "\n摘要：" + content
        if url:
            line += "\n链接：" + url
        lines.append(line)
    return "\n\n".join(lines).strip()


def build_study_helper_messages(question_text, search_context=""):
    system_prompt = (
        "你是一个谨慎的学习辅导助手。"
        "请根据用户给出的题目文本做简短分析，优先输出可直接作答的结果。"
        "如果提供了外部检索资料，必须优先依据资料回答，不要再用知识截止时间作为借口。"
        "如果题目信息不完整或资料不足，要明确指出不确定性，不要编造。"
    )
    user_prompt = (
        "请分析下面这道题，尽量保持简洁。\n\n"
        "输出格式必须严格为：\n"
        "建议答案：...\n\n"
        "考点：...\n"
        "解析：...\n\n"
        "输出规则：\n"
        "1. 单选题只输出一个大写字母，例如 A。\n"
        "2. 多选题只输出连续大写字母，例如 ACD，不要加顿号、逗号或空格。\n"
        "3. 判断题输出 对 或 错。\n"
        "4. 填空、简答、计算类题目，输出你认为最可能的简短答案；如果无法可靠判断，明确写 不确定。\n"
        "5. 不要在 建议答案 一行里添加多余解释。\n\n"
        "6. 如果已经提供外部检索资料，请基于检索资料作答，不要回答“我不了解 2026 年之后的信息”之类的话。\n\n"
        + ("可参考的最新检索资料：\n" + search_context + "\n\n" if search_context else "")
        + "题目内容：\n"
        + question_text
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]


def call_chat_completion(messages):
    """调用 OpenAI 兼容的对话接口，返回去掉思考过程后的文本。"""
    if not study_helper_api_key.strip():
        raise Exception("study_helper_api_key 为空，请先在脚本顶部填入自己的 API Key")

    request_url = build_study_helper_request_url()
    payload = {
        "model": study_helper_model,
        "messages": messages,
        "temperature": study_helper_temperature
    }
    try:
        response = request_with_retry(
            "POST", request_url,
            retries=3,
            idempotent=True,
            headers=build_study_helper_headers(),
            json=payload,
            timeout=max(request_timeout, 60)
        )
    except requests.RequestException as e:
        raise Exception("AI 网络请求失败: " + str(e) + "；当前请求地址为 " + request_url)
    if study_helper_debug_enabled:
        print("study helper status: " + str(response.status_code) + " -> " + request_url)

    if not (200 <= response.status_code < 300):
        raise Exception("AI 请求失败: " + str(response.status_code) + " " + (response.text[:300] if response.text else ""))

    try:
        payload = json.loads(response.text)
    except Exception:
        raise Exception("AI 返回的不是 JSON：" + response.text[:200] + "；请检查 study_helper_api_url 是否填对")
    choices = payload.get("choices", []) if isinstance(payload, dict) else []
    if not isinstance(choices, list) or len(choices) == 0:
        raise Exception("AI 返回结果缺少 choices：" + response.text[:200])

    message = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
    content = message.get("content", "") if isinstance(message, dict) else ""
    # 推理模型可能把思考过程放在 <think> 里，去掉它，避免从思考过程里误抽答案
    content = re.sub(r"(?s)<think>.*?</think>", "", str(content or "")).strip()
    if not content:
        raise Exception("AI 返回内容为空")
    return content


def normalize_ai_answer_text(content):
    """统一 AI 输出格式：把"答案：/作答结果："统一成"建议答案："，并让各字段各占一行。"""
    content = str(content or "").strip()
    content = re.sub(r"(?:作答结果|建议答案|(?<!建议)答案)\s*[:：]\s*", "建议答案：", content)
    content = re.sub(r"\s*(建议答案：|考点：|解析：)", r"\n\1", content)
    return re.sub(r"\n{2,}", "\n", content).strip()


def call_study_helper_ai(question_text, search_context=""):
    content = call_chat_completion(build_study_helper_messages(question_text, search_context))
    return normalize_ai_answer_text(content)


def extract_ai_suggested_answer(result_text):
    matched = re.search(r"建议答案：\s*(.+)", str(result_text))
    if not matched:
        return ""
    answer = normalize_text(matched.group(1))
    return answer


def normalize_option_label(label_text):
    label_text = normalize_text(label_text).upper()
    label_text = re.sub(r"[^A-Z0-9]", "", label_text)
    return label_text


def extract_answer_labels(answer_text):
    """从 AI 的建议答案里提取选项字母。只认两种形式，宁可提不出也不乱提：
    1) 整段只有字母（允许分隔符和"选/答案为"等字样），如 "ACD"、"A、C、D"、"选B"
    2) 开头的一串字母，后面跟着非字母内容，如 "B（A项错误）" -> B，"ACD. 理由..." -> ACD
    像 "A DNA复制" 这种，只取开头的 A，不会把 DNA 里的 D 也当成选项。"""
    answer_text = normalize_text(answer_text).upper()
    if not answer_text:
        return []

    def dedupe(letters):
        ordered = []
        for letter in letters:
            if letter not in ordered:
                ordered.append(letter)
        return ordered

    compact = re.sub(r"[\s,，、;/；和及]+", "", answer_text)
    for word in ("建议", "答案", "选项", "选", "项", "为", "是"):
        compact = compact.replace(word, "")
    compact = compact.strip(".。")
    if re.fullmatch(r"[A-Z]+", compact):
        return dedupe(compact)

    body = re.sub(r"^(?:(?:建议)?答案|选项?)?\s*(?:为|是)?\s*", "", answer_text)
    # "A、C、D 理由..." 这种用分隔符隔开的单个字母
    matched = re.match(r"^([A-Z](?:[\s,，、和及]+[A-Z](?![A-Z0-9]))*)(?![A-Z0-9])", body)
    if not matched:
        # "ACD. 理由..." 这种连写的字母
        matched = re.match(r"^([A-Z]+)(?![A-Z0-9])", body)
    if matched:
        return dedupe(re.findall(r"[A-Z]", matched.group(1)))
    return []


def ensure_study_helper_ready():
    if not study_helper_enabled:
        raise Exception("study_helper_enabled=False，已关闭 AI 学习辅助模式。")
    if not study_helper_api_key.strip():
        raise Exception("study_helper_api_key 为空，请先在脚本顶部填入自己的 API Key")


def strip_html_tags(text):
    text = str(text).replace("&nbsp;", " ")
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|tr|h1|h2|h3|h4|h5|h6)>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return normalize_text(text)


def flatten_text_parts(value, limit=30):
    parts = []

    def append_text(item):
        if len(parts) >= limit:
            return
        if item is None:
            return
        if isinstance(item, str):
            text = strip_html_tags(item)
            if text and text not in parts:
                parts.append(text)
            return
        if isinstance(item, (int, float)) and not isinstance(item, bool):
            parts.append(str(item))
            return
        if isinstance(item, list):
            for child in item:
                append_text(child)
                if len(parts) >= limit:
                    break
            return
        if isinstance(item, dict):
            preferred_keys = (
                "text", "content", "title", "stem", "body", "description",
                "desc", "value", "name", "label", "html", "option_text"
            )
            visited = set()
            for key in preferred_keys:
                if key in item:
                    visited.add(key)
                    append_text(item.get(key))
                    if len(parts) >= limit:
                        return
            for key, child in item.items():
                if key in visited:
                    continue
                append_text(child)
                if len(parts) >= limit:
                    return

    append_text(value)
    return parts


def extract_text(value, limit=30):
    return "\n".join(flatten_text_parts(value, limit=limit)).strip()


def collect_values_by_keys(node, target_keys, results=None, limit=50):
    if results is None:
        results = []
    if len(results) >= limit:
        return results

    if isinstance(node, dict):
        for key, value in node.items():
            if key in target_keys:
                results.append(value)
                if len(results) >= limit:
                    return results
            collect_values_by_keys(value, target_keys, results, limit)
            if len(results) >= limit:
                return results
    elif isinstance(node, list):
        for item in node:
            collect_values_by_keys(item, target_keys, results, limit)
            if len(results) >= limit:
                return results
    return results


def extract_first_text_by_keys(node, target_keys):
    for value in collect_values_by_keys(node, target_keys):
        text = extract_text(value)
        if text:
            return text
    return ""


def analyze_question_text(question_text, title=None):
    ensure_study_helper_ready()
    search_context = ""
    if search_helper_enabled and is_search_worthy_question(question_text):
        query_text = extract_search_query(question_text)
        print("检测到时效性题目，正在搜索最新资料...")
        if study_helper_debug_enabled:
            print("search query: " + query_text)
        try:
            search_context = search_latest_context(question_text)
            if search_context:
                print("已获取最新检索资料。")
                if study_helper_debug_enabled:
                    print("search context preview: " + search_context[:300])
            else:
                print("未获取到可用检索资料，改用模型直接分析。")
        except Exception as e:
            print("搜索增强失败，改用模型直接分析：" + str(e))

    print("正在请求 AI 分析，请稍候...")
    result = call_study_helper_ai(question_text, search_context)
    suggested_answer = extract_ai_suggested_answer(result)
    print("\n--- " + (title or "AI 分析结果") + " ---")
    print(result)
    if suggested_answer:
        print("提取到的建议答案：" + suggested_answer)
    return {
        "result_text": result,
        "suggested_answer": suggested_answer
    }


def build_discussion_timestamp():
    return str(int(round(time.time() * 1000)))


def build_discussion_referer(discussion_item):
    raw = discussion_item.get("raw", {})
    forum_id = discussion_item["id"]
    if isinstance(raw, dict):
        forum_id = raw.get("forum_id") or raw.get("forumid") or forum_id
    return url_root + "proj/ims/" + str(university_id) + "/forum/" + str(forum_id)


def build_discussion_headers(discussion_item):
    request_headers = dict(headers)
    request_headers["Accept"] = "application/json, text/plain, */*"
    request_headers["Platform-Id"] = "3"
    request_headers["Terminal-Type"] = "web"
    request_headers["University-Id"] = university_id
    request_headers["X-Client"] = "web"
    request_headers["X-Csrftoken"] = csrftoken
    request_headers["Xtbz"] = "cloud"
    request_headers["X-Requested-With"] = "XMLHttpRequest"
    request_headers["Origin"] = url_root.rstrip("/")
    request_headers["Referer"] = build_discussion_referer(discussion_item)
    return request_headers


def build_discussion_fetch_url(classroom_id, discussion_id, sku_id):
    return url_root + discussion_fetch_path.format(
        date=build_discussion_timestamp(),
        classroom_id=classroom_id,
        sku_id=sku_id,
        discussion_id=discussion_id
    )


def build_discussion_post_url():
    return url_root + discussion_post_path.format(uv_id=university_id)


def build_discussion_comment_list_url(topic_id):
    return url_root + discussion_comment_list_path.format(
        topic_id=topic_id,
        date=build_discussion_timestamp()
    )


def extract_exam_system_access_token_from_value(raw_value):
    raw_value = str(raw_value).strip()
    if not raw_value:
        return ""

    matched = re.search(r"x_access_token=([^;\\s]+)", raw_value)
    if matched:
        return matched.group(1).strip()
    return raw_value


def decode_exam_token_payload(access_token):
    access_token = extract_exam_system_access_token_from_value(access_token)
    if not access_token:
        return {}

    try:
        parts = access_token.split(".")
        if len(parts) < 2:
            return {}
        payload_part = parts[1]
        padding = "=" * ((4 - len(payload_part) % 4) % 4)
        decoded = base64.urlsafe_b64decode(payload_part + padding).decode("utf-8")
        payload = json.loads(decoded)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def build_course_domain():
    parsed = urlparse(url_root)
    return parsed.netloc


def build_course_scheme():
    parsed = urlparse(url_root)
    return parsed.scheme or "https"


def build_course_browser_cookies():
    course_domain = build_course_domain()
    if not course_domain:
        raise Exception("url_root 为空或格式不正确，无法注入课程登录 cookie")

    cookies = []
    for name, value in (
        ("csrftoken", csrftoken),
        ("sessionid", sessionid),
        ("university_id", university_id),
        ("platform_id", "3"),
        ("platform_type", "1"),
        ("xtbz", "cloud"),
    ):
        value = str(value).strip()
        if not value:
            continue
        cookies.append({
            "name": name,
            "value": value,
            "domain": course_domain,
            "path": "/",
            "httpOnly": False,
            "secure": True,
            "sameSite": "Lax"
        })
    return cookies


def extract_exam_context_from_cookies(cookies):
    for cookie in cookies:
        if not isinstance(cookie, dict):
            continue
        name = cookie.get("name")
        if name != "x_access_token":
            continue
        access_token = extract_exam_system_access_token_from_value(cookie.get("value", ""))
        if not access_token:
            continue
        domain = str(cookie.get("domain", "")).lstrip(".")
        if not domain:
            continue
        base_url = build_course_scheme() + "://" + domain
        payload = decode_exam_token_payload(access_token)
        exam_id = payload.get("eid")
        if exam_id in (None, ""):
            continue
        return {
            "exam_id": exam_id,
            "access_token": access_token,
            "base_url": base_url
        }
    return None


def extract_exam_context_from_page_storage(page):
    try:
        storage_data = page.evaluate(
            """() => ({
                cookie: document.cookie || "",
                local: Object.assign({}, window.localStorage || {}),
                session: Object.assign({}, window.sessionStorage || {})
            })"""
        )
    except Exception:
        return None

    candidate_values = [storage_data.get("cookie", "")]
    for bucket_name in ("local", "session"):
        bucket = storage_data.get(bucket_name, {})
        if isinstance(bucket, dict):
            candidate_values.extend(bucket.values())

    for value in candidate_values:
        access_token = extract_exam_system_access_token_from_value(value)
        if not access_token or access_token == str(value).strip() and "." not in access_token:
            continue
        payload = decode_exam_token_payload(access_token)
        exam_id = payload.get("eid")
        if exam_id in (None, ""):
            continue
        parsed = urlparse(page.url)
        base_url = (parsed.scheme or "https") + "://" + parsed.netloc if parsed.netloc else ""
        if not base_url:
            continue
        return {
            "exam_id": exam_id,
            "access_token": access_token,
            "base_url": base_url
        }
    return None


def select_active_exam_page(context, current_page=None):
    pages = list(context.pages)
    exam_system_pages = []
    course_exam_pages = []
    for page in pages:
        page_url = str(page.url or "")
        if is_exam_system_page(page):
            exam_system_pages.append(page)
        elif "/exam/" in page_url or "yuketang.cn/exam" in page_url or "exam_room" in page_url:
            course_exam_pages.append(page)
    if exam_system_pages:
        return exam_system_pages[-1]
    if course_exam_pages:
        return course_exam_pages[-1]
    if pages:
        return pages[-1]
    return current_page


def is_exam_system_page(page):
    if not page:
        return False
    parsed = urlparse(str(page.url or ""))
    current_domain = parsed.netloc.lower()
    course_domain = build_course_domain().lower()
    return bool(current_domain) and current_domain != course_domain


def is_exam_start_page(page):
    if not page:
        return False
    page_url = str(page.url or "")
    return "/start/" in page_url


def wait_for_exam_page_transition(context, current_page, previous_urls=None):
    previous_urls = set(previous_urls or [])
    for _ in range(12):
        candidate_page = select_active_exam_page(context, current_page)
        candidate_url = str(candidate_page.url or "") if candidate_page else ""
        if candidate_page and (candidate_url not in previous_urls or is_exam_system_page(candidate_page)):
            try:
                candidate_page.wait_for_load_state("domcontentloaded", timeout=exam_browser_action_timeout_ms)
            except Exception:
                pass
            return candidate_page
        if current_page:
            current_page.wait_for_timeout(300)
    return select_active_exam_page(context, current_page)


def click_first_exam_entry_and_wait_for_new_page(context, page):
    previous_urls = [str(one_page.url or "") for one_page in context.pages]
    clicked = None
    new_page = None
    try:
        with context.expect_page(timeout=exam_browser_timeout_ms) as new_page_info:
            clicked = try_click_exam_entry_button(page, on_exam_system_page=False)
        new_page = new_page_info.value
    except PlaywrightTimeoutError:
        clicked = clicked or try_click_exam_entry_button(page, on_exam_system_page=False)
    except Exception:
        clicked = clicked or try_click_exam_entry_button(page, on_exam_system_page=False)

    if not clicked:
        return None, None

    target_page = new_page or wait_for_exam_page_transition(context, page, previous_urls)
    if target_page:
        try:
            target_page.wait_for_load_state("domcontentloaded", timeout=exam_browser_timeout_ms)
        except Exception:
            pass
        try:
            target_page.wait_for_load_state("networkidle", timeout=exam_browser_action_timeout_ms)
        except Exception:
            pass
        target_page.wait_for_timeout(1200)
    return clicked, target_page


def extract_exam_context_from_browser(context, current_page=None):
    exam_context = extract_exam_context_from_cookies(context.cookies())
    if exam_context:
        return exam_context

    pages = list(context.pages)
    if current_page and current_page not in pages:
        pages.append(current_page)
    for page in reversed(pages):
        exam_context = extract_exam_context_from_page_storage(page)
        if exam_context:
            return exam_context
    return None


def log_exam_browser_state(context, page, click_history):
    if not exam_browser_debug_enabled:
        return
    try:
        print("browser pages:")
        for index, one_page in enumerate(context.pages):
            print("  [" + str(index) + "] " + str(one_page.url))
        cookies = context.cookies()
        cookie_names = [str(cookie.get("name", "")) for cookie in cookies if isinstance(cookie, dict)]
        print("browser cookies: " + ", ".join(cookie_names))
        if page:
            print("active page: " + str(page.url))
        if click_history:
            print("click history: " + " -> ".join(click_history))
    except Exception:
        pass


def iter_page_and_frame_contexts(page):
    try:
        frames = list(page.frames)
    except Exception:
        frames = []
    return [page] + [frame for frame in frames if frame is not page]


def try_click_text_in_context(target, text, selectors):
    escaped_text = re.escape(text)
    exact_pattern = re.compile(r"^\s*" + escaped_text + r"\s*$")
    fuzzy_pattern = re.compile(escaped_text)

    role_candidates = (
        ("button", exact_pattern),
        ("button", fuzzy_pattern),
        ("link", exact_pattern),
        ("link", fuzzy_pattern),
    )
    for role_name, pattern in role_candidates:
        try:
            locator = target.get_by_role(role_name, name=pattern)
            if locator.count() > 0:
                locator.first.scroll_into_view_if_needed(timeout=exam_browser_action_timeout_ms)
                locator.first.click(timeout=exam_browser_action_timeout_ms, force=True)
                return True
        except Exception:
            pass

    for selector in selectors:
        # span/div/p 这类容器用模糊匹配会命中最外层的整页容器，然后在页面中心点错东西，
        # 所以它们只按"文字完全相同"匹配；真正的按钮/链接才允许模糊匹配
        patterns = (exact_pattern,) if selector in ("span", "div", "p") else (exact_pattern, fuzzy_pattern)
        for pattern in patterns:
            try:
                locator = target.locator(selector).filter(has_text=pattern)
                if locator.count() > 0:
                    locator.first.scroll_into_view_if_needed(timeout=exam_browser_action_timeout_ms)
                    locator.first.click(timeout=exam_browser_action_timeout_ms, force=True)
                    return True
            except Exception:
                continue

    input_selectors = (
        "input[type='button']",
        "input[type='submit']",
        "input[type='reset']"
    )
    for input_selector in input_selectors:
        for attr_name in ("value", "aria-label", "title"):
            try:
                locator = target.locator(input_selector + "[" + attr_name + "*='" + text + "']")
                if locator.count() > 0:
                    locator.first.scroll_into_view_if_needed(timeout=exam_browser_action_timeout_ms)
                    locator.first.click(timeout=exam_browser_action_timeout_ms, force=True)
                    return True
            except Exception:
                continue
    return False


def try_click_exam_start_modal_confirm(page):
    target_selectors = (
        ".el-dialog__wrapper button",
        ".el-dialog button",
        ".ant-modal button",
        ".modal button",
        ".dialog button",
        ".popup button",
        "button"
    )
    exact_pattern = re.compile(r"^\s*开始\s*$")
    for target in iter_page_and_frame_contexts(page):
        for selector in target_selectors:
            try:
                locator = target.locator(selector).filter(has_text=exact_pattern)
                if locator.count() > 0:
                    locator.first.scroll_into_view_if_needed(timeout=exam_browser_action_timeout_ms)
                    locator.first.click(timeout=exam_browser_action_timeout_ms, force=True)
                    if exam_browser_debug_enabled:
                        print("clicked exam start modal confirm: 开始")
                    return True
            except Exception:
                continue

        try:
            locator = target.get_by_role("button", name=exact_pattern)
            if locator.count() > 0:
                locator.first.scroll_into_view_if_needed(timeout=exam_browser_action_timeout_ms)
                locator.first.click(timeout=exam_browser_action_timeout_ms, force=True)
                if exam_browser_debug_enabled:
                    print("clicked exam start modal role button: 开始")
                return True
        except Exception:
            pass
    return False


def try_click_exam_entry_button(page, on_exam_system_page=False):
    if on_exam_system_page:
        candidate_texts = (
            "开始考试",
            "开始答题",
            "进入考试",
            "开始",
            "继续",
            "继续考试",
            "继续答题"
        )
    else:
        candidate_texts = (
            "继续答题",
            "开始答题",
            "进入考试",
            "继续考试"
        )
    selectors = (
        "button",
        "a",
        "[role='button']",
        ".btn",
        ".button",
        ".ant-btn",
        "span",
        "div",
        "p"
    )

    for target in iter_page_and_frame_contexts(page):
        for text in candidate_texts:
            if try_click_text_in_context(target, text, selectors):
                if exam_browser_debug_enabled:
                    target_name = "frame" if target is not page else "page"
                    print("clicked " + target_name + " button text: " + text)
                return text
    return None


def launch_exam_browser(playwright):
    """优先用 Playwright 自带的 Chromium；没装时退回系统自带的 Edge / Chrome，免去 playwright install。"""
    errors = []
    for channel in (None, "msedge", "chrome"):
        try:
            if channel:
                return playwright.chromium.launch(headless=exam_browser_headless, channel=channel)
            return playwright.chromium.launch(headless=exam_browser_headless)
        except Exception as e:
            errors.append((channel or "chromium") + ": " + str(e).strip().splitlines()[0][:200])
    raise Exception("找不到可用的浏览器（Chromium / Edge / Chrome 都启动失败），"
                    "请安装 Edge 或运行 playwright install chromium。详情：" + " | ".join(errors))


def resolve_exam_context_by_browser(exam_item, course):
    if sync_playwright is None:
        raise Exception("未安装 playwright，请先执行 pip install playwright 并运行 playwright install")

    exam_page_url = build_exam_page_url(course["course_sign"], course["classroom_id"], exam_item["id"])
    with sync_playwright() as playwright:
        browser = launch_exam_browser(playwright)
        context = browser.new_context(user_agent=user_agent)
        try:
            cookies = build_course_browser_cookies()
            if cookies:
                context.add_cookies(cookies)
            page = context.new_page()
            page.goto(exam_page_url, wait_until="domcontentloaded", timeout=exam_browser_timeout_ms)
            try:
                page.wait_for_load_state("networkidle", timeout=exam_browser_action_timeout_ms)
            except PlaywrightTimeoutError:
                pass

            page = select_active_exam_page(context, page)
            click_history = []
            exam_context = extract_exam_context_from_browser(context, page)

            # 第一阶段：在课程页只点击一次“开始答题/继续答题”，然后等待新考试页出现
            if not is_exam_system_page(page):
                first_click, target_page = click_first_exam_entry_and_wait_for_new_page(context, page)
                if first_click:
                    click_history.append(first_click)
                    if target_page:
                        page = target_page
                    exam_context = extract_exam_context_from_browser(context, page)

            # 第二阶段：只在新的考试系统页里继续点击“开始”
            for _ in range(exam_browser_max_click_rounds):
                page = select_active_exam_page(context, page)
                exam_context = extract_exam_context_from_browser(context, page)
                if is_exam_start_page(page):
                    second_click = try_click_exam_start_modal_confirm(page)
                    if second_click:
                        click_history.append("开始")
                        try:
                            page.wait_for_load_state("networkidle", timeout=exam_browser_action_timeout_ms)
                        except PlaywrightTimeoutError:
                            pass
                        page.wait_for_timeout(1200)
                        continue
                    page.wait_for_timeout(1000)
                    continue
                if exam_context:
                    show_paper_probe = try_fetch_exam_show_paper_payload(exam_context)
                    if show_paper_probe.get("ok"):
                        return exam_context
                    if show_paper_probe.get("errcode") != 10103:
                        log_exam_browser_state(context, page, click_history)
                        raise Exception(
                            "浏览器已拿到考试上下文，但 show_paper 仍不可用："
                            + str(show_paper_probe.get("errcode"))
                            + " "
                            + str(show_paper_probe.get("errmsg", ""))
                        )

                if not is_exam_system_page(page):
                    page = wait_for_exam_page_transition(context, page)
                    continue

                second_click = try_click_exam_entry_button(page, on_exam_system_page=True)
                if not second_click:
                    page.wait_for_timeout(1500)
                    continue

                click_history.append(second_click)
                try:
                    page.wait_for_load_state("networkidle", timeout=exam_browser_action_timeout_ms)
                except PlaywrightTimeoutError:
                    pass
                page.wait_for_timeout(1200)

            exam_context = extract_exam_context_from_browser(context, page)
            if exam_context:
                show_paper_probe = try_fetch_exam_show_paper_payload(exam_context)
                if show_paper_probe.get("ok"):
                    return exam_context
                if show_paper_probe.get("errcode") == 10103:
                    log_exam_browser_state(context, page, click_history)
                    raise Exception(
                        "浏览器已进入考试页面，但第二个开始按钮仍未成功触发答卷状态"
                        + ("，已点击：" + " -> ".join(click_history) if click_history else "")
                        + ("，当前页面：" + str(page.url) if page else "")
                    )
                log_exam_browser_state(context, page, click_history)
                raise Exception(
                    "浏览器已拿到考试上下文，但 show_paper 仍不可用："
                    + str(show_paper_probe.get("errcode"))
                    + " "
                    + str(show_paper_probe.get("errmsg", ""))
                )

            log_exam_browser_state(context, page, click_history)
            raise Exception(
                "浏览器自动进入考试后仍未获取到 x_access_token"
                + ("，已点击：" + " -> ".join(click_history) if click_history else "")
                + ("，当前页面：" + str(page.url) if page else "")
            )
        finally:
            context.close()
            browser.close()


def resolve_exam_context(exam_item, course):
    if not exam_browser_auto_context_enabled:
        raise Exception("当前版本只支持浏览器自动获取考试上下文，请开启 exam_browser_auto_context_enabled")
    return resolve_exam_context_by_browser(exam_item, course)


def build_exam_page_url(course_sign, classroom_id, leaf_id):
    return url_root + "pro/lms/" + str(course_sign) + "/" + str(classroom_id) + "/exam/" + str(leaf_id)


def build_exam_system_show_paper_url(exam_base_url, exam_id):
    return exam_base_url.rstrip("/") + "/exam_room/show_paper?exam_id=" + str(exam_id)


def build_exam_system_answer_url(exam_base_url):
    return exam_base_url.rstrip("/") + "/exam_room/answer_problem"


def build_exam_system_entry_info_url(exam_base_url, exam_id):
    return exam_base_url.rstrip("/") + "/exam_room/entry_info?exam_id=" + str(exam_id)


def build_exam_system_cover_url(exam_base_url, exam_id):
    return exam_base_url.rstrip("/") + "/exam_room/cover?exam_id=" + str(exam_id)


def build_exam_system_headers(exam_base_url, exam_id, access_token):
    access_token = extract_exam_system_access_token_from_value(access_token)
    if not access_token:
        raise Exception("当前考试上下文缺少 x_access_token")

    exam_base_url = str(exam_base_url).strip().rstrip("/")
    if not exam_base_url:
        raise Exception("当前考试上下文缺少考试系统域名")

    return {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Cookie": "xt_lang=zh; x_access_token=" + access_token,
        "Origin": exam_base_url,
        "Referer": exam_base_url + "/exam/" + str(exam_id) + "?isFrom=1",
        "User-Agent": headers["User-Agent"],
        "X-Client": "web",
        "Xtbz": "cloud"
    }


def try_fetch_exam_show_paper_payload(exam_context):
    exam_id = exam_context["exam_id"]
    exam_base_url = exam_context["base_url"]
    access_token = exam_context["access_token"]
    fetch_url = build_exam_system_show_paper_url(exam_base_url, exam_id)
    response = request_with_retry(
        "GET", fetch_url,
        headers=build_exam_system_headers(exam_base_url, exam_id, access_token)
    )
    try:
        payload = json.loads(response.text)
    except Exception:
        return {
            "ok": False,
            "status_code": response.status_code,
            "payload": None,
            "message": "show_paper 返回的不是 JSON"
        }

    errcode = payload.get("errcode") if isinstance(payload, dict) else None
    errmsg = payload.get("errmsg", "") if isinstance(payload, dict) else ""
    return {
        "ok": errcode in (None, 0),
        "status_code": response.status_code,
        "payload": payload,
        "errcode": errcode,
        "errmsg": errmsg
    }


def fetch_exam_show_paper(exam_context):
    exam_id = exam_context["exam_id"]
    exam_base_url = exam_context["base_url"]
    access_token = exam_context["access_token"]
    warmup_urls = [
        build_exam_system_entry_info_url(exam_base_url, exam_id),
        build_exam_system_cover_url(exam_base_url, exam_id)
    ]
    for warmup_url in warmup_urls:
        warmup_response = request_with_retry(
            "GET", warmup_url,
            headers=build_exam_system_headers(exam_base_url, exam_id, access_token)
        )
        if exam_fetch_debug_enabled:
            print("exam system warmup status: " + str(warmup_response.status_code) + " -> " + warmup_url)

    fetch_url = build_exam_system_show_paper_url(exam_base_url, exam_id)
    response = request_with_retry(
        "GET", fetch_url,
        headers=build_exam_system_headers(exam_base_url, exam_id, access_token)
    )
    try:
        payload = json.loads(response.text)
    except Exception:
        raise Exception(
            "show_paper 返回的不是 JSON，status="
            + str(response.status_code)
            + " body="
            + str(response.text[:240])
            + "；请确认 exam_id 正确、x_access_token 未过期，且你已在浏览器里真正开始考试"
        )
    if exam_fetch_debug_enabled:
        print("show paper fetch status: " + str(response.status_code) + " -> " + fetch_url)
    if not isinstance(payload, dict):
        raise Exception("invalid show_paper response")
    if payload.get("errcode") not in (None, 0):
        raise Exception("show_paper errcode: " + str(payload.get("errcode")) + " " + str(payload.get("errmsg", "")))
    return payload

def extract_problem_id(problem):
    for key in ("problem_id", "ProblemID", "id"):
        value = problem.get(key) if isinstance(problem, dict) else None
        if value not in (None, ""):
            return value
    return None


def fetch_exam_answered_results(exam_context):
    """读取考试当前的已答记录（cache_results），返回 [{problem_id, result, time}, ...]。
    读取失败时直接抛异常：如果当成"0 题已答"，已经答过的题会被重新作答。"""
    exam_id = exam_context["exam_id"]
    fetch_url = exam_context["base_url"].rstrip("/") + "/exam_room/cache_results?exam_id=" + str(exam_id)
    response = request_with_retry(
        "GET", fetch_url,
        headers=build_exam_system_headers(exam_context["base_url"], exam_id, exam_context["access_token"])
    )
    try:
        payload = json.loads(response.text)
    except Exception:
        raise Exception("读取已答记录失败：返回的不是 JSON（HTTP " + str(response.status_code) + "）")
    if not isinstance(payload, dict) or payload.get("errcode") not in (None, 0):
        errcode = payload.get("errcode") if isinstance(payload, dict) else None
        errmsg = payload.get("errmsg", "") if isinstance(payload, dict) else ""
        raise Exception("读取已答记录失败：errcode " + str(errcode) + " " + str(errmsg))
    results = (payload.get("data") or {}).get("results")
    if results is None:
        return []
    if not isinstance(results, list):
        raise Exception("读取已答记录失败：results 格式异常")
    return results


def submit_exam_paper(exam_context):
    """交卷（不可逆）。payload 结构来自考试前端真实请求：
    {"results": [{"problem_id", "result", "time", "showAnswer", "isAnswered", "isSave"}, ...]}
    注意：不带 exam_id 字段。
    """
    exam_id = exam_context["exam_id"]
    exam_base_url = exam_context["base_url"]
    access_token = exam_context["access_token"]
    records = fetch_exam_answered_results(exam_context)
    if not records:
        raise Exception("服务端没有已答记录，无法交卷")

    results = []
    for record in records:
        results.append({
            "problem_id": int(record.get("problem_id")),
            "result": record.get("result") or [],
            "time": int(record.get("time") or 0),
            "showAnswer": "",
            "isAnswered": True,
            "isSave": True
        })
    payload = {"results": results}
    submit_url = exam_base_url.rstrip("/") + "/exam_room/submit_paper"
    response = request_with_retry(
        "POST", submit_url,
        idempotent=False,
        headers=build_exam_system_headers(exam_base_url, exam_id, access_token),
        json=payload
    )
    try:
        result = json.loads(response.text)
    except Exception:
        result = {"errcode": -1, "errmsg": response.text[:200]}
    if result.get("errcode") not in (None, 0):
        raise Exception("交卷失败: errcode " + str(result.get("errcode")) + " " + str(result.get("errmsg", "")))
    return payload, result


def looks_like_exam_problem(problem):
    if not isinstance(problem, dict):
        return False

    stem_text = extract_first_text_by_keys(
        problem,
        ("stem", "content", "title", "description", "body", "Body", "question", "text", "problem")
    )
    option_values = collect_values_by_keys(
        problem,
        ("options", "Options", "option_list", "choice_list", "choices"),
        limit=10
    )
    return bool(
        stem_text
        or option_values
        or problem.get("problem_id")
        or problem.get("ProblemID")
        or problem.get("id")
    )


def extract_exam_problem_list(payload):
    candidate_lists = collect_values_by_keys(
        payload,
        ("problems", "problem_list", "question_list", "questions", "items"),
        limit=30
    )
    for candidate in candidate_lists:
        if not isinstance(candidate, list):
            continue
        problems = [item for item in candidate if looks_like_exam_problem(item)]
        if problems:
            return problems
    return []


def build_option_label(index):
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    if index < len(alphabet):
        return alphabet[index]
    return "选项" + str(index + 1)


def extract_problem_options(problem):
    option_lists = collect_values_by_keys(
        problem,
        ("options", "Options", "option_list", "choice_list", "choices"),
        limit=10
    )
    for option_list in option_lists:
        if not isinstance(option_list, list):
            continue
        formatted_options = []
        for index, option in enumerate(option_list):
            option_label = ""
            option_text = ""
            option_id = None
            submit_value = None
            if isinstance(option, dict):
                option_label = extract_first_text_by_keys(option, ("key", "label", "name", "seq", "index"))
                option_text = extract_first_text_by_keys(
                    option,
                    ("content", "text", "value", "body", "Body", "description", "desc", "title", "option_text")
                )
                submit_value = option.get("key")
                option_id = (
                    option.get("id")
                    or option.get("option_id")
                    or option.get("choice_id")
                    or option.get("item_id")
                    or option.get("OptionID")
                    or option.get("value")
                )
            else:
                option_text = extract_text(option)

            option_label = normalize_text(option_label).strip(".、:：)）")
            if not option_text:
                # 判断题的选项常是 {"key": "true"/"false", "value": ""}，value 为空，
                # 不能直接丢弃，否则判断题会被判成"没有选项"而永远答不出来
                key_text = normalize_text(submit_value).lower()
                if key_text in ("true", "false"):
                    option_text = "正确" if key_text == "true" else "错误"
                else:
                    continue
            if not option_label or len(option_label) > 8:
                option_label = build_option_label(index)
            formatted_options.append({
                "label": option_label,
                "normalized_label": normalize_option_label(option_label),
                "text": option_text,
                "id": option_id,
                "submit_value": submit_value if submit_value not in (None, "") else option_label
            })
        if formatted_options:
            return formatted_options
    return []


def format_option_line(option_item):
    option_id_text = ""
    if option_item.get("id") not in (None, ""):
        option_id_text = " [option_id=" + str(option_item["id"]) + "]"
    return option_item["label"] + ". " + option_item["text"] + option_id_text


def build_answer_result_values(matched_options):
    result_values = []
    for option_item in matched_options:
        submit_value = option_item.get("submit_value")
        if submit_value in (None, ""):
            submit_value = option_item.get("label")
        submit_value = str(submit_value)
        if submit_value not in result_values:
            result_values.append(submit_value)
    return result_values


def submit_exam_problem_answer(exam_context, problem, matched_options, answered_problem_ids):
    exam_id = exam_context["exam_id"]
    exam_base_url = exam_context["base_url"]
    access_token = exam_context["access_token"]
    problem_id = extract_problem_id(problem)
    if problem_id is None:
        raise Exception("当前题目缺少 problem_id，无法自动提交")

    result_values = build_answer_result_values(matched_options)
    if not result_values:
        raise Exception("当前题目没有可提交的答案")

    # 注意：不要带 record 字段，实测带上会返回 errcode 10011（参数错误）。
    # 前端考试页提交时也不带该字段，服务端自己维护答题记录。
    payload = {
        "exam_id": int(exam_id),
        "results": [
            {
                "problem_id": int(problem_id),
                "result": result_values,
                "time": int(round(time.time() * 1000))
            }
        ]
    }
    response = request_with_retry(
        "POST", build_exam_system_answer_url(exam_base_url),
        idempotent=False,
        headers=build_exam_system_headers(exam_base_url, exam_id, access_token),
        json=payload
    )
    try:
        response_payload = json.loads(response.text)
    except Exception:
        raise Exception("answer_problem 返回的不是 JSON（HTTP " + str(response.status_code) + "）：" + response.text[:200])
    if exam_fetch_debug_enabled:
        print("answer submit status: " + str(response.status_code) + " -> " + build_exam_system_answer_url(exam_base_url))
    if not isinstance(response_payload, dict):
        raise Exception("invalid answer_problem response")
    if response_payload.get("errcode") not in (None, 0):
        raise Exception("answer_problem errcode: " + str(response_payload.get("errcode")) + " " + str(response_payload.get("errmsg", "")))
    return payload, response_payload


def detect_problem_kind(problem):
    """识别题型，返回 "single" / "multiple" / "judge"，认不出返回 None。
    兼容数字编码（与作业接口一致：1 单选、2 多选、3 投票、6 判断）、英文类型名和中文题型名。"""
    if not isinstance(problem, dict):
        return None
    candidates = [problem]
    if isinstance(problem.get("content"), dict):
        candidates.append(problem["content"])
    type_keys = (
        "ProblemType", "problem_type", "Type", "type", "TypeText", "type_text",
        "problem_type_name", "problem_type_text", "question_type", "display_type"
    )
    for node in candidates:
        for key in type_keys:
            value = node.get(key)
            if value in (None, "") or isinstance(value, (dict, list, bool)):
                continue
            text = normalize_text(value).lower()
            if text == "1" or "single" in text or "单选" in text:
                return "single"
            if text in ("2", "3") or "multiple" in text or "多选" in text or "投票" in text or "vote" in text or "polling" in text:
                return "multiple"
            if text == "6" or "judge" in text or "判断" in text or "truefalse" in text:
                return "judge"
    return None


def match_answer_to_options(problem, suggested_answer):
    """把 AI 建议答案匹配到选项。考试每题只有一次机会，所以拿不准就返回 []（交给人工），不猜。"""
    options = extract_problem_options(problem)
    if not suggested_answer or not options:
        return []
    kind = detect_problem_kind(problem)

    # 判断题专用分支：选项是 true/false，直接按语义判断，比字面匹配可靠
    submit_values = {str(option_item.get("submit_value")).lower() for option_item in options}
    if submit_values == {"true", "false"}:
        target_value = parse_true_false_answer(suggested_answer)
        if target_value:
            for option_item in options:
                if str(option_item.get("submit_value")).lower() == target_value:
                    return [option_item]
        return []

    # 判断题的另一种形态：选项是 A/B，显示为 √/×、对/错、正确/错误 等。
    # 先认字母（"B"），认不出再按对错语义匹配（"×"、"错误"、"false"）。
    if len(options) == 2:
        option_values = [
            parse_true_false_answer(option_item["text"])
            if len(strip_html_tags(html.unescape(str(option_item["text"])))) <= 4 else None
            for option_item in options
        ]
        if set(option_values) == {"true", "false"}:
            labels = extract_answer_labels(suggested_answer)
            if len(labels) == 1:
                for option_item in options:
                    if option_item["normalized_label"] == labels[0]:
                        return [option_item]
            target_value = parse_true_false_answer(suggested_answer)
            if target_value:
                return [options[option_values.index(target_value)]]
            return []

    option_map = {}
    for option_item in options:
        normalized_label = option_item["normalized_label"]
        if normalized_label and normalized_label not in option_map:
            option_map[normalized_label] = option_item

    matched_options = []
    labels = extract_answer_labels(suggested_answer)
    for label in labels:
        option_item = option_map.get(label)
        if not option_item:
            # AI 给了不存在的选项字母，说明它没读对题，整题交给人工
            return []
        if option_item not in matched_options:
            matched_options.append(option_item)

    if matched_options:
        if kind == "single" and len(matched_options) > 1:
            print("[注意] 单选题 AI 给出了多个选项 " + "".join(labels) + "，不自动提交")
            return []
        return matched_options

    # 按选项原文匹配：只在恰好命中一个选项时采用，并且多选题不走这条路
    if kind == "multiple":
        return []
    answer_text = normalize_text(suggested_answer)
    for option_item in options:
        option_text = normalize_text(option_item["text"])
        if len(option_text) < 2:
            continue
        if answer_text == option_text or answer_text in option_text or option_text in answer_text:
            matched_options.append(option_item)

    if len(matched_options) == 1:
        return matched_options
    if len(matched_options) > 1:
        return []

    if answer_text in ("对", "正确", "是"):
        keywords = ("对", "正确", "是")
    elif answer_text in ("错", "错误", "否"):
        keywords = ("错", "错误", "否")
    else:
        keywords = ()

    for option_item in options:
        option_text = normalize_text(option_item["text"])
        if keywords and any(keyword in option_text for keyword in keywords):
            matched_options.append(option_item)

    return matched_options if len(matched_options) == 1 else []


def format_exam_problem(problem, index):
    problem_type = extract_first_text_by_keys(
        problem,
        ("problem_type_name", "problem_type_text", "problem_type", "display_type", "type_text", "question_type", "TypeText", "Type")
    )
    stem_text = extract_first_text_by_keys(
        problem,
        ("stem", "content", "title", "description", "body", "Body", "question", "text", "problem")
    )
    stem_text = stem_text or "未能识别题干，请结合考试页面人工确认。"
    option_lines = extract_problem_options(problem)

    lines = ["第" + str(index) + "题"]
    if problem_type:
        lines.append("题型：" + problem_type)
    lines.append("题干：" + stem_text)
    if option_lines:
        lines.append("选项：")
        for option_line in option_lines:
            lines.append(format_option_line(option_line))

    return "\n".join(lines).strip()


def run_exam_ai_helper_for_exam(exam_item, course):
    exam_context = resolve_exam_context(exam_item, course)
    exam_id = exam_context["exam_id"]
    if exam_id is None:
        raise Exception("cannot resolve exam_id for exam node")

    print("\n=== 自动进入考试并调用 AI 分析 ===")
    print("考试节点：" + str(exam_item["name"]))
    print("考试页面：" + build_exam_page_url(course["course_sign"], course["classroom_id"], exam_item["id"]))
    print("exam_id: " + str(exam_id))
    print("exam_system_base_url: " + str(exam_context["base_url"]))
    print("show_paper: " + build_exam_system_show_paper_url(exam_context["base_url"], exam_id))

    payload = fetch_exam_show_paper(exam_context)
    problems = extract_exam_problem_list(payload)
    if not problems:
        raise Exception("show_paper 已请求成功，但未能解析出题目列表")

    print("共识别到 " + str(len(problems)) + " 道题。")

    # 先读服务端已答记录，避免重复作答（考试每题只有一次机会）
    answered_problem_ids = []
    try:
        answered_records = fetch_exam_answered_results(exam_context)
    except Exception as e:
        raise Exception("拿不到服务端已答记录，为避免重复作答，本场考试不自动答题：" + str(e))
    for record in answered_records:
        try:
            answered_problem_ids.append(int(record.get("problem_id")))
        except Exception:
            continue
    answered_id_set = {str(pid) for pid in answered_problem_ids}
    print("服务端已有答题记录：" + str(len(answered_problem_ids)) + " 题，本次只补未答的。")

    unanswered_items = []
    skipped_answered = 0
    for question_number in range(1, len(problems) + 1):
        problem = problems[question_number - 1]
        current_problem_id = extract_problem_id(problem)
        if current_problem_id is not None and str(current_problem_id) in answered_id_set:
            skipped_answered += 1
            continue
        question_text = format_exam_problem(problem, question_number)
        print("\n" + question_text)
        try:
            analysis = analyze_question_text(question_text, "第" + str(question_number) + "题 AI 分析")
            matched_options = match_answer_to_options(problem, analysis["suggested_answer"])
            if matched_options:
                print("程序匹配到的选项：")
                for matched_option in matched_options:
                    print(format_option_line(matched_option))
                if exam_auto_submit_enabled:
                    try:
                        submit_payload, _ = submit_exam_problem_answer(exam_context, problem, matched_options, answered_problem_ids)
                        print("已自动提交答案：" + str(submit_payload["results"][0]["result"]))
                        problem_id = extract_problem_id(problem)
                        if problem_id not in answered_problem_ids:
                            answered_problem_ids.append(problem_id)
                            answered_id_set.add(str(problem_id))
                    except Exception as e:
                        unanswered_items.append({
                            "question_number": question_number,
                            "reason": "已匹配答案但自动提交失败: " + str(e)
                        })
                        print("第" + str(question_number) + "题自动提交失败: " + str(e))
                else:
                    unanswered_items.append({
                        "question_number": question_number,
                        "reason": "已匹配答案，但 exam_auto_submit_enabled=False，未自动提交"
                    })
            else:
                print("程序暂未匹配到具体选项，请人工确认。")
                unanswered_items.append({
                    "question_number": question_number,
                    "reason": "未匹配到可提交选项"
                })
        except Exception as e:
            print("第" + str(question_number) + "题分析失败: " + str(e))
            unanswered_items.append({
                "question_number": question_number,
                "reason": "分析失败: " + str(e)
            })

    print("本次考试题目分析完成。")
    if skipped_answered:
        print("跳过已答题目：" + str(skipped_answered) + " 题（服务端已有记录，不重复作答）")
    if unanswered_items:
        print("以下题目未成功答出：")
        for item in unanswered_items:
            print("第" + str(item["question_number"]) + "题 - " + item["reason"])
    else:
        print("所有待答题目都已成功匹配并提交。")

    if exam_auto_submit_paper_enabled:
        if unanswered_items:
            print("仍有未答题目，跳过自动交卷。")
        else:
            print("\n=== 自动交卷（exam_auto_submit_paper_enabled=True）===")
            try:
                _, result = submit_exam_paper(exam_context)
                print("交卷成功：" + json.dumps(result, ensure_ascii=False)[:200])
            except Exception as exc:
                print("交卷失败：" + str(exc))


def fetch_discussion_topic(classroom_id, discussion_item, sku_id):
    """返回 (topic_id, 讨论题文本)。"""
    fetch_url = build_discussion_fetch_url(classroom_id, discussion_item["id"], sku_id)
    response = request_with_retry("GET", fetch_url, headers=build_discussion_headers(discussion_item))
    payload = json.loads(response.text)
    if discussion_debug_enabled:
        print("discussion fetch status: " + str(response.status_code) + " -> " + fetch_url)

    topic_id = None
    topic_text = ""
    if isinstance(payload, dict):
        data = payload.get("data", {})
        if isinstance(data, dict):
            content = data.get("content", {})
            if isinstance(content, dict):
                topic_id = content.get("topic_id") or content.get("id")
                topic_text = extract_text(content.get("text") or content.get("content") or "")
            if topic_id is None:
                topic_id = data.get("topic_id") or data.get("id")
            if not topic_text:
                topic_text = extract_first_text_by_keys(data, ("text", "title", "content"))
    if topic_id is None:
        if isinstance(payload, dict):
            print("discussion fetch keys: " + str(list(payload.keys())[:20]))
        raise Exception("cannot find topic_id in discussion response")

    if not topic_text:
        topic_text = str(discussion_item.get("name") or "")
    return topic_id, topic_text


def extract_comment_text(comment):
    if not isinstance(comment, dict):
        return None
    content = comment.get("content", {})
    if isinstance(content, dict):
        text = normalize_text(content.get("text", ""))
        if text:
            return text
    value = comment.get("text")
    if isinstance(value, str) and normalize_text(value):
        return normalize_text(value)
    return None


def iter_discussion_comments(payload):
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    if not isinstance(data, dict):
        return
    for list_key in ("new_comment_list", "good_comment_list"):
        comment_list = data.get(list_key, {})
        if not isinstance(comment_list, dict):
            continue
        results = comment_list.get("results", [])
        if not isinstance(results, list):
            continue
        for comment in results:
            if isinstance(comment, dict):
                yield comment


def comment_author_ids(comment):
    ids = set()
    for key in ("user_id", "uid", "userId", "author_id"):
        value = comment.get(key)
        if value not in (None, "") and not isinstance(value, (dict, list)):
            ids.add(str(value))
    for key in ("user", "author", "user_info"):
        node = comment.get(key)
        if isinstance(node, dict):
            for sub_key in ("user_id", "uid", "id", "userId"):
                value = node.get(sub_key)
                if value not in (None, "") and not isinstance(value, (dict, list)):
                    ids.add(str(value))
    return ids


def fetch_discussion_comments(discussion_item, topic_id):
    """返回 (评论文本列表, 我是否已经评论过)。"""
    response = request_with_retry(
        "GET", build_discussion_comment_list_url(topic_id),
        headers=build_discussion_headers(discussion_item)
    )
    payload = json.loads(response.text)
    if discussion_debug_enabled:
        print("discussion comment fetch status: " + str(response.status_code))

    texts = []
    already_commented = False
    for comment in iter_discussion_comments(payload):
        if current_user_id and str(current_user_id) in comment_author_ids(comment):
            already_commented = True
        text = extract_comment_text(comment)
        if text and text not in texts:
            texts.append(text)
    return texts, already_commented


def get_discussion_record_path():
    import os
    if os.path.isabs(discussion_record_file):
        return discussion_record_file
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), discussion_record_file)


def load_discussion_records():
    try:
        with open(get_discussion_record_path(), "r", encoding="utf-8") as fp:
            records = json.load(fp)
        return records if isinstance(records, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        print("[提示] 读取讨论记录文件失败，按空记录处理：" + str(e))
        return {}


def save_discussion_record(topic_id, discussion_name):
    records = load_discussion_records()
    records[str(topic_id)] = {
        "name": str(discussion_name),
        "time": time.strftime("%Y-%m-%d %H:%M:%S")
    }
    try:
        with open(get_discussion_record_path(), "w", encoding="utf-8") as fp:
            json.dump(records, fp, ensure_ascii=False, indent=2)
    except Exception as e:
        print("[提示] 写入讨论记录文件失败（下次可能重复发帖）：" + str(e))


def is_study_helper_configured():
    return bool(
        study_helper_enabled
        and str(study_helper_api_key).strip()
        and str(study_helper_api_url).strip()
    )


def generate_discussion_reply(topic_text, sample_comments):
    reference = ""
    if sample_comments:
        reference = "\n\n其他同学的部分回复（仅供了解讨论方向，禁止照抄或改写其中句子）：\n" + "\n".join(
            "- " + text[:150] for text in sample_comments[:3]
        )
    messages = [
        {
            "role": "system",
            "content": "你在帮一名大学生写课程讨论区的回复。回复要有自己的观点，语言自然，不要分点列表，不要复述题目。"
        },
        {
            "role": "user",
            "content": "讨论题：\n" + topic_text[:800] + reference + "\n\n请直接输出一段 80~150 字的回复正文，不要加任何前缀。"
        }
    ]
    reply = normalize_text(call_chat_completion(messages)).strip("\"“”")
    if len(reply) < 10:
        raise Exception("AI 生成的回复过短：" + reply)
    return reply[:500]


def post_discussion_v2_comment(discussion_item, content, topic_id):
    payload = {
        "to_user": 0,
        "topic_id": int(topic_id),
        "content": {
            "accessory_list": [],
            "text": content,
            "upload_images": []
        },
        "anchor": 0
    }
    post_url = build_discussion_post_url()
    response = request_with_retry(
        "POST", post_url,
        idempotent=False,
        headers=build_discussion_headers(discussion_item),
        json=payload
    )
    if discussion_debug_enabled:
        print("discussion send status: " + str(response.status_code) + " -> " + post_url)
    if not (200 <= response.status_code < 300):
        return False, str(response.status_code) + " " + (response.text[:240] if response.text else "")
    # HTTP 200 不代表成功，接口可能在 JSON 里返回错误
    try:
        body = json.loads(response.text)
    except Exception:
        body = None
    if isinstance(body, dict):
        if body.get("success") is False or body.get("errcode") not in (None, 0) or body.get("code") not in (None, 0):
            return False, response.text[:240]
    return True, "ok"


# ==================== 作业(Homework) 自动识别 + AI 作答 + 提交 ====================
# 雨课堂作业题目是「字体加密」的：题干/选项的 DOM 文本是乱码，
# 靠一个随每次请求动态生成的 TTF 字体把乱码"画"成真实汉字。
# 解密原理：字体里每个字形名都是假的，但字形轮廓和基准字体完全一致，
# 所以用基准字体预先算出「轮廓指纹 -> 真实字符」索引（font_index.json），
# 拿到作业响应后用同一套指纹反查，即可还原明文。

_homework_font_index = None
_homework_font_decoder_cache = {}


def get_homework_font_index():
    global _homework_font_index
    if _homework_font_index is not None:
        return _homework_font_index
    import os
    index_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "font_index.json")
    if not os.path.exists(index_path):
        raise Exception("缺少 font_index.json，无法解密作业题目，请确认该文件与脚本在同一目录")
    with open(index_path, "r", encoding="utf-8") as fp:
        _homework_font_index = json.load(fp)
    return _homework_font_index


def build_homework_font_decoder(font_url):
    """下载某次作业响应配对的字体，返回 {密文字符: 真实字符} 解码表。"""
    if not font_url:
        return {}
    if font_url in _homework_font_decoder_cache:
        return _homework_font_decoder_cache[font_url]
    try:
        from fontTools.ttLib import TTFont
        from fontTools.pens.recordingPen import RecordingPen
        import io
        import hashlib
    except Exception as exc:
        raise Exception("缺少 fonttools 依赖，请执行 pip install fonttools（" + str(exc) + "）")

    index = get_homework_font_index()
    font_bytes = request_with_retry("GET", font_url).content
    font = TTFont(io.BytesIO(font_bytes))
    glyph_set = font.getGlyphSet()
    best_cmap = font.getBestCmap()
    decoder = {}
    for code_point, glyph_name in best_cmap.items():
        try:
            pen = RecordingPen()
            glyph_set[glyph_name].draw(pen)
            points = []
            for _op, args in pen.value:
                for item in args:
                    if isinstance(item, tuple) and len(item) == 2 and all(isinstance(v, (int, float)) for v in item):
                        points.append((round(item[0], 2), round(item[1], 2)))
            if not points:
                continue
            key = hashlib.md5(repr(tuple(points)).encode()).hexdigest()
            real_char = index.get(key)
            if real_char:
                decoder[chr(code_point)] = real_char
        except Exception:
            continue
    _homework_font_decoder_cache[font_url] = decoder
    if homework_debug_enabled:
        print("[作业] 字体解码表 " + str(len(decoder)) + "/" + str(len(best_cmap)) + " 条")
    return decoder


def decode_homework_html(html_text, decoder):
    """只解密 encrypted-font span 里的字符，span 外的正常文字原样保留。"""
    if not html_text:
        return ""
    text = str(html_text)

    def decode_span(match):
        inner = match.group(1)
        return "".join(decoder.get(ch, ch) for ch in inner)

    text = re.sub(r'<span[^>]*xuetangx-com-encrypted-font[^>]*>(.*?)</span>', decode_span, text, flags=re.S)
    return normalize_text(strip_html_tags(text))


def fetch_homework_leaf_info(classroom_id, leaf_id):
    url = (url_root + "mooc-api/v1/lms/learn/leaf_info/" + str(classroom_id) + "/" + str(leaf_id) +
           "/?classroom_id=" + str(classroom_id))
    resp = request_with_retry("GET", url, headers=headers)
    return json.loads(resp.text).get("data") or {}


def fetch_homework_exercise(classroom_id, sku_id, leaf):
    leaf_info = fetch_homework_leaf_info(classroom_id, leaf.get("id"))
    exercise_id = ((leaf_info.get("content_info") or {}).get("leaf_type_id"))
    if not exercise_id:
        raise Exception("拿不到作业 exercise_id（leaf_id=" + str(leaf.get("id")) + "）")
    url = (url_root + "mooc-api/v1/lms/exercise/get_exercise_list/" + str(exercise_id) + "/" +
           str(sku_id) + "/")
    resp = request_with_retry("GET", url, headers=headers)
    data = json.loads(resp.text).get("data") or {}
    data["_exercise_id"] = exercise_id
    return data


def build_homework_question_text(index, problem, decoder):
    content = problem.get("content") or {}
    problem_type = int(content.get("ProblemType") or 0)
    type_text = content.get("TypeText") or content.get("Type") or ""
    body = decode_homework_html(content.get("Body"), decoder)
    lines = ["第" + str(index) + "题", "题型：" + str(type_text), "题干：" + body]
    options = content.get("Options") or []
    if problem_type == 6:
        lines.append("选项：true 表示「正确」，false 表示「错误」")
    else:
        for option in options:
            lines.append(str(option.get("key")) + ". " + decode_homework_html(option.get("value"), decoder))
    if problem_type == 3:
        lines.append("说明：这是投票题，属于多选题性质，请选出所有符合题意的选项（可多个），答案输出连续大写字母，例如 ACD。")
    elif problem_type == 2:
        lines.append("说明：这是多选题，请选出所有正确选项，答案输出连续大写字母，例如 ACD。")
    return "\n".join(lines), problem_type, options


def build_homework_answer(problem_type, options, ai_result):
    """把 AI 的文本结果转成接口要求的 answer 数组；无法解析时返回 None。"""
    result_text = str(ai_result or "")
    matched = re.search(r"建议答案：\s*(.+)", result_text)
    answer_segment = matched.group(1) if matched else result_text

    if problem_type == 6:
        value = parse_true_false_answer(answer_segment)
        return [value] if value else None

    valid_keys = [str(option.get("key")).upper() for option in options if option.get("key")]
    labels = extract_answer_labels(answer_segment)
    labels = [label for label in labels if label in valid_keys]
    if not labels:
        if problem_type == 3 and valid_keys:
            # 投票题没有标准答案，AI 解析失败时至少投第一个选项，保证作业能完成
            return [valid_keys[0]]
        return None
    if problem_type == 1:
        # 单选题 AI 给了多个字母，说明它自己拿不准，宁可跳过也不乱交
        return [labels[0]] if len(labels) == 1 else None
    if problem_type in (2, 3):
        return labels
    return None


def submit_homework_problem(classroom_id, problem_id, answer_list):
    url = url_root + "mooc-api/v1/lms/exercise/problem_apply/"
    payload = {
        "classroom_id": int(classroom_id),
        "problem_id": int(problem_id),
        "answer": answer_list
    }
    resp = request_with_retry("POST", url, idempotent=False, headers=headers, json=payload)
    try:
        return json.loads(resp.text)
    except Exception:
        return {"success": False, "raw": resp.text[:300]}


def one_homework_helper(homework_item, course):
    name = homework_item["name"]
    leaf = homework_item["raw"]
    classroom_id = course["classroom_id"]
    sku_id = course["sku_id"]
    print("\n作业节点: " + str(name))

    exercise = fetch_homework_exercise(classroom_id, sku_id, leaf)
    decoder = build_homework_font_decoder(exercise.get("font"))
    if not decoder:
        raise Exception("字体解码表为空，无法解密题目")

    problems = exercise.get("problems") or []
    if not problems:
        print("  该作业没有题目，跳过")
        return
    print("  题目数: " + str(len(problems)) + " | 允许尝试次数: " + str(exercise.get("max_retry")))

    for problem in problems:
        index = problem.get("index")
        user_info = problem.get("user") or {}
        if user_info.get("submit_time"):
            print("  第" + str(index) + "题已经提交过，跳过")
            continue
        try:
            question_text, problem_type, options = build_homework_question_text(index, problem, decoder)
            print("\n" + question_text)
            if problem_type not in (1, 2, 3, 6):
                print("  [跳过] 暂不支持的题型（ProblemType=" + str(problem_type) + "），避免乱提交")
                continue
            if not homework_ai_helper_enabled:
                print("  homework_ai_helper_enabled=False，只识别不答题")
                continue
            ai_result = call_study_helper_ai(question_text)
            print("  AI: " + normalize_text(ai_result).replace("\n", " ")[:240])
            answer = build_homework_answer(problem_type, options, ai_result)
            if not answer:
                print("  [跳过] 解析不出答案")
                continue
            print("  作答: " + str(answer))
            if not homework_auto_submit_enabled:
                print("  homework_auto_submit_enabled=False，未提交")
                continue
            response = submit_homework_problem(classroom_id, problem.get("problem_id"), answer)
            if response.get("success"):
                print("  提交成功")
            else:
                print("  提交失败: " + str(response)[:240])
        except LoginExpiredError:
            raise
        except Exception as exc:
            print("  第" + str(index) + "题处理失败: " + exc.__class__.__name__ + " " + str(exc))
        time.sleep(1)


def get_course_learning_items(course_name, classroom_id, course_sign):
    chapter_url = url_root + "mooc-api/v1/lms/learn/course/chapter?cid=" + str(classroom_id) + "&term=latest&uv_id=" + university_id + "&sign=" + course_sign
    chapter_response = request_with_retry("GET", chapter_url, headers=headers)
    chapter_json = json.loads(chapter_response.text)
    learning_items = []
    try:
        for chapter in chapter_json["data"]["course_chapter"]:
            for section in chapter["section_leaf_list"]:
                current_leafs = section["leaf_list"] if "leaf_list" in section else [section]
                for leaf in current_leafs:
                    if leaf.get("leaf_type") in (leaf_type["video"], leaf_type["discussion"], leaf_type["exam"], leaf_type["homework"]):
                        learning_items.append({
                            "id": leaf.get("id"),
                            "name": leaf.get("name", ""),
                            "leaf_type": leaf.get("leaf_type"),
                            "raw": leaf
                        })
        video_count = len([i for i in learning_items if i["leaf_type"] == leaf_type["video"]])
        discussion_count = len([i for i in learning_items if i["leaf_type"] == leaf_type["discussion"]])
        exam_count = len([i for i in learning_items if i["leaf_type"] == leaf_type["exam"]])
        homework_count = len([i for i in learning_items if i["leaf_type"] == leaf_type["homework"]])
        print(course_name + "：视频 " + str(video_count) + " 个，讨论 " + str(discussion_count) + " 个，作业 " + str(homework_count) + " 个，考试 " + str(exam_count) + " 个")
        return learning_items
    except Exception:
        print("fail while getting chapter data!!! please re-run this program!")
        raise Exception("fail while getting chapter data!!! please re-run this program!")


def one_discussion_helper(discussion_item, classroomid, sku_id):
    discussion_name = discussion_item["name"]
    print("discussion node: " + str(discussion_name))
    try:
        topic_id, topic_text = fetch_discussion_topic(classroomid, discussion_item, sku_id)
    except LoginExpiredError:
        raise
    except Exception as e:
        print("discussion fetch failed: " + str(e))
        return 0

    # 1) 本地记录：这台电脑上发过的讨论不再发
    if str(topic_id) in load_discussion_records():
        print("本地记录显示已在该讨论发过言，跳过")
        return 0

    try:
        comment_texts, already_commented = fetch_discussion_comments(discussion_item, topic_id)
    except LoginExpiredError:
        raise
    except Exception as e:
        print("评论抓取失败，为避免重复发帖，跳过该讨论：" + str(e))
        return 0

    # 2) 服务端评论列表里已经有自己的评论
    if already_commented:
        print("评论区里已经有你的发言，跳过")
        save_discussion_record(topic_id, discussion_name)
        return 0

    reply_text = ""
    if discussion_ai_reply_enabled and is_study_helper_configured():
        try:
            reply_text = generate_discussion_reply(topic_text, comment_texts)
            print("AI 生成的回复：" + reply_text[:80] + ("..." if len(reply_text) > 80 else ""))
        except Exception as e:
            print("AI 生成讨论回复失败：" + str(e))

    if not reply_text:
        if not discussion_copy_fallback_enabled:
            print("没有可用的原创回复（AI 未配置或失败），且未开启 discussion_copy_fallback_enabled，跳过该讨论")
            return 0
        if not comment_texts:
            print("评论区为空，没有可参考的评论，跳过")
            return 0
        reply_text = comment_texts[0]
        print("[注意] 照抄第一条评论（容易被查重）：" + reply_text[:80] + ("..." if len(reply_text) > 80 else ""))

    if copy_to_clipboard(reply_text):
        print("回复内容已复制到剪贴板。")

    if not discussion_send_enabled:
        print("discussion_send_enabled=False, skip sending.")
        return 0

    try:
        ok, message = post_discussion_v2_comment(discussion_item, reply_text, topic_id)
    except LoginExpiredError:
        raise
    except Exception as e:
        # 发送超时时服务端可能已经收到，宁可漏发也不重复发，所以也记一笔
        print("discussion send error（可能已发送，已记录以防重复）：" + str(e))
        save_discussion_record(topic_id, discussion_name)
        return 0
    if ok:
        save_discussion_record(topic_id, discussion_name)
        print("discussion sent successfully.")
        return 1

    print("discussion send failed. Error: " + str(message))
    return 0


def run_course(course, user_id):
    learning_items = get_course_learning_items(course["course_name"], course["classroom_id"], course["course_sign"])
    exam_items = []
    for item in learning_items:
        try:
            if item["leaf_type"] == leaf_type["video"] and video_auto_watch_enabled:
                one_video_watcher(item["id"], item["name"], course["course_id"], user_id, course["classroom_id"], course["sku_id"])
            elif item["leaf_type"] == leaf_type["video"]:
                print("skip video watcher: " + str(item["name"]))
            elif item["leaf_type"] == leaf_type["discussion"] and discussion_helper_enabled:
                one_discussion_helper(item, course["classroom_id"], course["sku_id"])
            elif item["leaf_type"] == leaf_type["exam"] and exam_helper_enabled:
                exam_items.append(item)
            elif item["leaf_type"] == leaf_type["homework"] and homework_helper_enabled:
                one_homework_helper(item, course)
            elif item["leaf_type"] == leaf_type["homework"]:
                print("skip homework helper: " + str(item["name"]))
        except LoginExpiredError:
            raise
        except Exception as e:
            # 单个节点失败（网络抖动、页面结构变化等）不应中断整门课
            print("[跳过] " + str(item.get("name")) + " 处理失败：" + e.__class__.__name__ + " " + str(e))

    exam_ai_ready = False
    if exam_items and exam_ai_helper_enabled:
        try:
            ensure_study_helper_ready()
            if not exam_browser_auto_context_enabled:
                raise Exception("当前版本只支持浏览器自动获取考试上下文，请开启 exam_browser_auto_context_enabled")
            if sync_playwright is None:
                raise Exception("未安装 playwright，请先执行 pip install playwright 并运行 playwright install")
            exam_ai_ready = True
        except Exception as e:
            print("考试 AI 辅助未启用：" + str(e))

    for exam_item in exam_items:
        if exam_ai_ready:
            try:
                run_exam_ai_helper_for_exam(exam_item, course)
            except LoginExpiredError:
                raise
            except Exception as e:
                print("exam ai helper failed: " + str(e))


def read_video_progress_node(progress_response, video_id):
    """从进度接口响应里取出该视频的进度节点，取不到返回 None。"""
    try:
        payload = json.loads(progress_response.text)
        node = (payload.get("data") or {}).get(str(video_id))
        return node if isinstance(node, dict) else None
    except Exception:
        return None


def is_video_completed(progress_response, node):
    if node is not None:
        return str(node.get("completed") or 0) == "1"
    matched = re.search(r'"completed":\s*(\d+)', progress_response.text or "")
    return bool(matched) and matched.group(1) == "1"


def one_video_watcher(video_id, video_name, cid, user_id, classroomid, skuid):
    video_id = str(video_id)
    classroomid = str(classroomid)
    url = url_root + "video-log/heartbeat/"
    get_url = url_root + "video-log/get_video_watch_progress/?cid=" + str(
        cid) + "&user_id=" + str(user_id) + "&classroom_id=" + classroomid + "&video_type=video&vtype=rate&video_id=" + str(
        video_id) + "&snapshot=1&term=latest&uv_id=" + str(university_id)
    progress = request_with_retry("GET", get_url, headers=headers)
    node = read_video_progress_node(progress, video_id)
    if is_video_completed(progress, node):
        print(video_name + "已经学习完毕，跳过")
        return 1
    print(video_name + "，尚未学习，现在开始自动学习")
    time.sleep(2)

    # 默认为0（即还没开始看）
    video_frame = 0
    val = 0
    completed = 0
    video_length = 4976.5  # 兜底值，正常情况下会从进度接口读到真实时长
    # 获取实际值（观看时长和完成率）
    if node is not None:
        if node.get("rate") is None:
            print("[跳过] 服务端没有返回该视频的进度（rate=None），video_id=" + video_id)
            return 0
        try:
            val = float(node.get("rate") or 0)
            completed = node.get("completed") or 0
            # 注意：last_point 是「上报过的最远位置」，watch_length 才是「实际计入的时长」。
            # cp 必须以 last_point 为基准往上加，否则永远追不上自己上报过的位置，会死锁。
            video_frame = max(float(node.get("watch_length") or 0), float(node.get("last_point") or 0))
            video_length = float(node.get("video_length") or video_length)
        except Exception as e:
            print("[提示] 进度数据格式异常（video_id=" + video_id + "），按 0 处理：" + e.__class__.__name__ + " " + str(e))
    else:
        print("[提示] 读不到该视频的历史进度（video_id=" + video_id + "），按 0 处理")

    # 新版雨课堂后端心跳规则（实测）：
    #   1) et 必须是 "heartbeat"，旧版的 "loadeddata" 不再记账
    #   2) 单次心跳最多只记 50 秒，超过部分直接丢弃，所以要分段循环补发
    #   3) tp 用真实播放器上报的 2.7
    #   4) cp 最多只能比视频时长多 9 秒，再多就报 "cp 10 seconds longer"
    #   5) 服务端 completed=1 时即算完成，此时 rate 可能只有 0.94x，不能只看 rate
    realtime = str(video_watch_mode).strip().lower() == "realtime"
    if realtime:
        speed = min(max(float(video_realtime_speed), 0.5), 2.0)
        if speed == int(speed):
            speed = int(speed)
        interval = max(float(video_heartbeat_interval), 1.0)
        step = min(interval * speed, 50.0)
        remaining_seconds = max(float(video_length) - float(video_frame), 0) / speed
        print("[慢速模式] " + str(speed) + " 倍速，预计还需约 " + str(int(remaining_seconds // 60) + 1) + " 分钟")
    else:
        speed = 2
        interval = max(float(video_fast_interval), 0.5)
        step = max(min(int(learning_rate), 50), 1)
    max_rounds = int(float(video_length) / step) + 40
    rounds = 0
    play_session = video_id + "_" + ''.join(random.sample('zyxwvutsrqponmlkjihgfedcba1234567890', 4))
    while not completed and float(val) <= 0.95 and rounds < max_rounds:
        rounds += 1
        beat_started = time.time()
        throttled_before = throttled_count
        video_frame = min(float(video_frame) + step, float(video_length) + 9)
        heart_data = {
            "i": 5,
            "et": "heartbeat",
            "p": "web",
            "n": "ali-cdn.xuetangx.com",
            "lob": "cloud4",
            "cp": round(float(video_frame), 1),
            "fp": 0,
            "tp": 2.7,
            "sp": speed,
            "ts": str(int(round(time.time() * 1000))),
            "u": int(user_id),
            "uip": "",
            "c": cid,
            "v": int(video_id),
            "skuid": skuid,
            "classroomid": classroomid,
            "cc": video_id,
            "d": video_length,
            "pg": play_session,
            "sq": 1,
            "t": "video"
        }
        data = {"heart_data": [heart_data]}
        r = request_with_retry("POST", url, idempotent=True, headers=headers, json=data)
        throttled = re.search(r"Expected available in(.+?)second", r.text or "")
        if throttled:
            try:
                delay_time = float(throttled.group(1).strip())
            except ValueError:
                delay_time = 5.0
            print("由于网络阻塞，万恶的雨课堂，要阻塞" + str(delay_time) + "秒")
            time.sleep(delay_time + 0.5)
            print("恢复工作啦～～")
            r = request_with_retry("POST", url, idempotent=True, headers=headers, json=data)
        if not (200 <= r.status_code < 300):
            print("[警告] 心跳被拒绝：HTTP " + str(r.status_code) + " " + (r.text or "")[:120])
        try:
            progress = request_with_retry("GET", get_url, headers=headers)
            node = read_video_progress_node(progress, video_id)
            if node is None:
                raise Exception("进度接口里没有该视频")
            if node.get("rate") is None:
                print("[跳过] 服务端不再返回该视频的进度（rate=None）")
                return 0
            val = float(node.get("rate") or 0)
            completed = node.get("completed") or 0
            video_frame = max(float(node.get("watch_length") or 0), float(node.get("last_point") or 0))
            print("学习进度为：\t" + str(round(val * 100, 2)) + "%/100%" + ("（已完成）" if completed else ""))
        except LoginExpiredError:
            raise
        except Exception as e:
            print("[提示] 心跳后仍读不到进度（video_id=" + video_id + "）：" + e.__class__.__name__ + " " + str(e))
        # 这一轮被限流（429 或"Expected available in"）就把心跳间隔翻倍，最多 30 秒
        if (throttled_count > throttled_before or throttled) and interval < 30:
            interval = min(interval * 2, 30.0)
            print("[限流] 服务器返回 429，心跳间隔放慢到 " + str(round(interval, 1)) + " 秒")
        # 按设定间隔发心跳（扣掉请求本身花掉的时间）
        time.sleep(max(interval - (time.time() - beat_started), 0.1))
    if not completed and float(val) <= 0.95:
        print("[警告] " + video_name + " 未能刷到完成状态，当前 " + str(round(float(val) * 100, 2)) + "%，已达最大尝试次数")
        return 0
    print("视频" + video_id + " " + video_name + "学习完成！")
    return 1


def fetch_user_id():
    user_id_url = url_root + "edu_admin/check_user_session/"
    id_response = request_with_retry("GET", user_id_url, headers=headers)
    user_id = None
    try:
        payload = json.loads(id_response.text)
        for value in collect_values_by_keys(payload, ("user_id",), limit=5):
            if isinstance(value, (int, str)) and str(value).strip().isdigit():
                user_id = str(value).strip()
                break
    except Exception:
        pass
    if user_id is None:
        matched = re.search(r'"user_id"\s*:\s*"?(\d+)', id_response.text or "")
        if matched:
            user_id = matched.group(1)
    if user_id is None:
        if "login" in str(id_response.url).lower() or "登录" in (id_response.text or ""):
            raise LoginExpiredError("获取 user_id 时被要求登录，cookie 已失效，请重新登录并更新 cookie")
        raise Exception("获取不了 user_id（HTTP " + str(id_response.status_code) + "），请检查 cookie 是否有效后重新运行")
    return user_id


def fetch_user_courses():
    your_courses = []
    get_classroom_id = url_root + "mooc-api/v1/lms/user/user-courses/?status=1&page=1&no_page=1&term=latest&uv_id=" + university_id + ""
    classroom_id_response = request_with_retry("GET", get_classroom_id, headers=headers)
    try:
        for ins in json.loads(classroom_id_response.text)["data"]["product_list"]:
            your_courses.append({
                "course_name": ins["course_name"],
                "classroom_id": ins["classroom_id"],
                "course_sign": ins["course_sign"],
                "sku_id": ins["sku_id"],
                "course_id": ins["course_id"]
            })
        return your_courses
    except Exception:
        print("fail while getting classroom_id!!! please re-run this program!")
        raise Exception("fail while getting classroom_id!!! please re-run this program!")


def run_course_menu():
    global current_user_id
    user_id = ""
    try:
        user_id = fetch_user_id()
    except LoginExpiredError:
        raise
    except Exception as e:
        if video_auto_watch_enabled:
            raise
        print("[提示] " + str(e) + "；讨论区将只依赖本地记录判断是否发过言")
    current_user_id = user_id
    your_courses = fetch_user_courses()

    for index, value in enumerate(your_courses):
        print("编号：" + str(index + 1) + " 课名：" + str(value["course_name"]))

    while True:
        number = input("你想刷哪门课呢？请输入编号。输入0表示全部课程都刷一遍\n").strip()
        # 输入不合法则重新输入
        if not number.isdigit() or int(number) > len(your_courses):
            print("输入不合法！")
            continue
        break

    if int(number) == 0:
        # 0 表示全部刷一遍
        for ins in your_courses:
            run_course(ins, user_id)
    else:
        # 指定序号的课程刷一遍
        run_course(your_courses[int(number) - 1], user_id)
    print("搞定啦")


def main():
    try:
        if missing_auth_config():
            print("[配置] 还没有雨课堂登录信息（缺 " + "、".join(missing_auth_config()) + "），先打开浏览器登录一次。")
            if not auto_login(ask_ai=True):
                print(MANUAL_LOGIN_HINT)
                return 1
        for attempt in (1, 2):
            try:
                run_course_menu()
                break
            except LoginExpiredError as e:
                print("\n[登录失效] " + str(e))
                if attempt == 1 and auto_login():
                    print("[自动登录] 已更新登录信息，重新开始。")
                    continue
                print("请运行 login.bat 重新登录（或手动更新 config_local.py 里的 cookie）后再运行。")
                return 2
    except KeyboardInterrupt:
        print("\n已手动停止。")
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
