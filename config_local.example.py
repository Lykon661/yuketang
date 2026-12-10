# -*- coding: utf-8 -*-
"""本地私有配置模板。

用法：
    copy config_local.example.py config_local.py
然后填入你自己的值。

config_local.py 已被 .gitignore 忽略，不会被提交到仓库。
里面的变量会在 videoHelper.py 读取完默认配置后覆盖同名配置。
"""

# ===== 雨课堂登录态 =====
# 一般不用手填：双击 login.bat（或直接 run.bat）会打开浏览器让你扫码登录，
# 登录后自动把下面四项写进 config_local.py；cookie 过期时再双击 login.bat 即可。
# 想手填的话：浏览器登录雨课堂后按 F12 -> Application -> Cookies，找到对应域名下的
# csrftoken / sessionid / university_id 三个字段
csrftoken = ""
sessionid = ""
university_id = ""

# 雨课堂域名，形如 https://你的学校.yuketang.cn/（必须带 https:// 和结尾斜杠）
url_root = ""

# 可选：不想逐个填上面三项时，把浏览器 F12 -> Network -> 任意请求的
# 「请求标头 -> Cookie」整条值粘到这里，脚本会自动解析出 csrftoken/sessionid/university_id
# 例：raw_cookie = "csrftoken=xxx; sessionid=yyy; university_id=zzz; platform_id=3; ..."
raw_cookie = ""

# ===== AI 配置（OpenAI 兼容接口）=====
# 填完整 URL 或只填到 /v1 都行：/v1 结尾会自动补成 /v1/chat/completions（MiniMax 域名补成它自己的路径）。
# DeepSeek 示例：https://api.deepseek.com/v1
study_helper_api_url = ""
study_helper_api_key = ""
study_helper_model = ""

# ===== 可选覆盖 =====
# 没有 Tavily 之类的搜索 API 时建议关闭
# search_helper_enabled = False

# ===== 视频刷课模式 =====
# "fast"：默认每 3 秒推进 30 秒，约 10 倍速；还嫌快或经常 429，可调大间隔：
# video_fast_interval = 5.0
# "realtime"：按真实时间 × 倍速推进，慢，但和真人开倍速看一样
# video_watch_mode = "realtime"
# video_realtime_speed = 2.0

# 建议换成你自己浏览器的 UA（F12 -> Console 输入 navigator.userAgent 回车）
# user_agent = ""

# ===== 讨论区 =====
# 默认用 AI 写原创回复；AI 不可用时是否退回照抄第一条评论（容易被查重）
# discussion_copy_fallback_enabled = False
