# -*- coding: utf-8 -*-
"""本地私有配置模板。

用法：
    copy config_local.example.py config_local.py
然后填入你自己的值。

config_local.py 已被 .gitignore 忽略，不会被提交到仓库。
里面的变量会在 videoHelper.py 读取完默认配置后覆盖同名配置。
"""

# ===== 雨课堂登录态 =====
# 浏览器登录雨课堂后按 F12 -> Application -> Cookies，找到对应域名下的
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
# 注意要填完整 URL。填到 /v1 结尾会被拼成 MiniMax 路径，非 MiniMax 服务商会失败。
# DeepSeek 示例：https://api.deepseek.com/v1/chat/completions
study_helper_api_url = ""
study_helper_api_key = ""
study_helper_model = ""

# ===== 可选覆盖 =====
# 没有 Tavily 之类的搜索 API 时建议关闭
# search_helper_enabled = False
