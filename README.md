# yuketangHelperSCUTLite

雨课堂课程辅助脚本。

## 致谢

本项目基于 [Cat1007/yuketangHelperSCUTLite](https://github.com/Cat1007/yuketangHelperSCUTLite) 进行二次开发和扩展。

## 下载即用（Windows 免安装版）

不想装 Python 的话，直接到 [Releases](https://github.com/Lykon661/yuketang/releases/latest) 下载 `yuketang-windows-x64-*.zip`：

1. 完整解压，双击 `run.bat`，首次会自动打开浏览器，在里面扫码登录雨课堂
2. 登录后脚本自动把域名和 cookie 写进 `config_local.py`，再按提示填 AI 接口（可跳过）
3. 之后照常选课开始；cookie 过期时双击 `login.bat` 重新登录即可，详见压缩包里的 `使用说明.txt`

压缩包内置 Python 运行环境和全部依赖，考试功能默认使用系统自带的 Edge / Chrome。
推送 `v*` 标签或在网页上发布 Release 时由 GitHub Actions 自动构建并上传（`.github/workflows/release.yml`）。

## 当前功能

- 自动刷课程视频
- 讨论区辅助回复
- 自动进入考试页面
- 自动读取考试题目
- 调用 LLM 分析题目并匹配选项
- 自动提交考试答案
- 对时效性题目调用搜索 API 做检索增强

## 运行环境

- Python 3.10+
- Windows 环境下建议直接使用本地 Python 运行
- 依赖见 `requirements.txt`

安装依赖：

```bash
pip install -r requirements.txt
playwright install
```

如果你的网络环境下安装较慢，推荐这样做：

1. `pip` 走国内镜像

```bash
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt
```

2. 再安装 Playwright 浏览器

```bash
playwright install
```

## 使用前配置

推荐用**私有配置文件**的方式填写，这样凭证不会被提交到仓库：

```bash
# 1. 复制模板
copy config_local.example.py config_local.py      # Windows
cp config_local.example.py config_local.py        # macOS / Linux

# 2. 编辑 config_local.py，填入自己的 cookie 和 AI 配置
```

`config_local.py` 已被 `.gitignore` 忽略，`videoHelper.py` 会自动 `from config_local import *` 覆盖同名配置项。

也可以直接改 `videoHelper.py` 顶部的配置，但**千万别把填了凭证的文件提交上去**。

### 课程登录信息（自动获取）

运行 `python login.py`（Windows 双击 `login.bat`），或直接运行 `videoHelper.py`：登录信息为空时会自动打开浏览器，
你在里面正常登录雨课堂（扫码即可），脚本读出当前域名和 cookie，写进 `config_local.py`，其他配置原样保留。

- 首次会问学校雨课堂网址，可以输 `scut` 这样的前缀或完整网址；直接回车则按你登录的页面自动识别
- 运行中遇到登录失效（401 / 被重定向到登录页）会自动打开浏览器重新登录一次，然后重新开始
- 换学校：`python login.py --new-domain`
- 浏览器沿用考试功能的顺序：Playwright 自带 Chromium → 系统 Edge → Chrome，免安装版无需额外下载
- 登录用独立的浏览器资料目录 `browser_profile/`（已在 `.gitignore` 里），不影响你平时的浏览器
- 不想自动登录：`config_local.py` 里设 `auto_login_enabled = False`，照旧手填下面几项

手动填写时需要：

- `csrftoken`
- `sessionid`
- `university_id`
- `url_root`

这些值需要在你已经登录雨课堂后，从浏览器开发者工具中获取。 [参考](https://blog.csdn.net/lenfranky/article/details/90316262)

> 嫌找 cookie 麻烦的话，可以直接把任意请求的**整条 Cookie 请求头**粘到 `raw_cookie`，
> 脚本会自动解析出 `csrftoken` / `sessionid` / `university_id` 三项。


### AI 配置

- `study_helper_api_url`
- `study_helper_api_key`
- `study_helper_model`

当前代码兼容两种写法：

- 完整接口地址，例如 `https://api.deepseek.com/v1/chat/completions`
- 只填到 `/v1`，例如 `https://api.deepseek.com/v1`，脚本会自动补成 `/v1/chat/completions`

MiniMax 域名填到 `/v1` 时会补成它自己的 `.../text/chatcompletion_v2`。
AI 请求遇到 429 / 5xx 会自动重试；推理模型输出的 `<think>` 思考过程会被去掉。

### 搜索配置

- `search_helper_enabled`
- `search_helper_api_url`
- `search_helper_api_key`

如果考试题目经常涉及最新时政、新闻、政策、科技进展，建议开启搜索增强。默认推荐使用 Tavily：

- `search_helper_api_url = "https://api.tavily.com/search"`

### 主要开关

- `video_auto_watch_enabled`
  `True` 表示刷视频，`False` 表示跳过视频只跑考试链路
- `video_watch_mode`
  `"fast"`（默认）每 `video_fast_interval` 秒（默认 3）推进 `learning_rate` 秒（默认 30），约 10 倍速，遇到 429 会自动放慢；
  `"realtime"` 按真实时间 × `video_realtime_speed`（默认 2 倍）推进，慢但和真人看一样
- `user_agent`
  请求使用的浏览器 UA，建议换成你自己浏览器的（F12 → Console 输入 `navigator.userAgent`）
- `discussion_helper_enabled`
  是否启用讨论区辅助。默认用 AI 写原创回复；已经发过言的讨论会自动跳过
  （本地记录在 `discussion_posted.json`，同时检查评论区里是否有自己的评论）
- `discussion_copy_fallback_enabled`
  AI 不可用时是否退回"照抄第一条评论"，默认 `False`（照抄容易被查重）
- `exam_helper_enabled`
  是否处理考试节点
- `exam_ai_helper_enabled`
  是否启用 AI 自动答题
- `exam_auto_submit_enabled`
  是否自动提交匹配出的答案
- `exam_browser_auto_context_enabled`
  是否启用浏览器自动进入考试并自动获取考试上下文
- `exam_browser_headless`
  是否无头运行浏览器。第一次调试建议设为 `False`
- `exam_browser_debug_enabled`
  是否打印浏览器调试信息。定位第二个考试页面按钮问题时建议临时设为 `True`

## 使用方法

1. 克隆或下载本仓库
2. 安装依赖
3. 在 `videoHelper.py` 中填入你自己的课程登录信息、AI 配置和搜索配置
4. 运行脚本

```bash
python videoHelper.py
```

5. 按终端提示选择课程编号

## 当前考试自动化流程

当前版本不再需要手动复制考试系统的 `x_access_token`。

脚本流程如下：

1. 读取课程列表和课程章节
2. 找到考试节点
3. 用 Playwright 自动打开考试页面
4. 自动点击课程页里的“开始答题 / 继续答题”
5. 在新打开的考试页中自动点击真正的“开始”
6. 从浏览器上下文中自动获取考试系统 token
7. 请求考试系统接口读取题目
8. 对题目做搜索增强和 LLM 分析
9. 匹配选项并自动提交答案
10. 最后汇总未成功答出的题目

### 考试模块修复说明

修复了三个导致「部分题目永远答不出来」的问题：

1. **判断题提取不到选项**
   考试接口里判断题的选项是 `[{"key": "true", "value": ""}, {"key": "false", "value": ""}]`，
   `value` 为空字符串。原逻辑 `if not option_text: continue` 会把两个选项全部丢弃，
   导致判断题被判定为「无选项」而直接跳过。现在会按 key 合成「正确 / 错误」。

2. **判断题答案匹配**
   新增判断题专用分支：按「对/错/正确/错误/true/false/√/×」等语义直接映射到
   `true` / `false`，不再依赖字面匹配。

3. **提交接口多传了 `record` 字段**
   原代码提交 `answer_problem` 时带了 `record: [...]`，实测服务端返回
   `errcode 10011`（参数错误），所有答案都提交失败。考试前端本身不传该字段，
   现已移除，提交正常。

4. **只补未答题目**
   新增读取 `/exam_room/cache_results?exam_id=...`（服务端已答记录），
   已答题目自动跳过，不会重复作答（考试每题只有一次机会），
   中断后重跑可以安全续答。

5. **拿不准就不交**
   单选题 AI 给出多个字母、给出不存在的选项、按选项原文匹配命中多个时，都不自动提交，
   留到最后的"未成功答出"列表里人工处理。读取服务端已答记录失败时，整场考试不自动作答。

## 稳定性说明

- 课程接口返回 401 或被重定向到登录页时，脚本会立即停下并提示重新抓 cookie，不再空转。
- 查询类请求遇到超时 / 429 / 5xx 会自动重试；作业提交、考试作答、交卷、发帖这类不能重复的请求
  超时后**不重试**，避免多消耗作答机会或重复发帖。
- 运行中按 Ctrl+C 可以随时停止。

## 测试

```bash
python -m unittest discover -s tests
```

## 搜索增强说明

当题目里出现明显的时效性特征时，脚本会优先尝试搜索，例如：

- 年份、日期
- 最新政策、会议、文件、报告
- 科技进展、首次飞行、发射、启动等新闻类题目

如果你想观察实际检索是否命中，可以把 `study_helper_debug_enabled` 临时改成 `True`，脚本会打印：

- 实际生成的搜索 query
- 检索结果预览

## 注意事项

- 本项目会直接调用你的课程登录态和 AI/搜索接口，请不要把自己的 cookie、API key 提交到公开仓库。
- 如果你已经把凭证填进源码并推送过，建议立即轮换：
  - 雨课堂登录态
  - LLM API key
  - 搜索 API key
- 自动考试依赖网页结构和考试系统接口，页面改版后可能需要重新调整按钮选择逻辑。
- 涉及时效性很强的题目时，建议开启搜索增强，否则模型可能因为知识截止时间而答不出来。

## 已知情况

- 部分考试页面会在点击第一次“开始答题”后新开一个标签页，脚本当前已按这个流程处理。
- 如果第二个考试页中的“开始”按钮文案或结构发生变化，可能需要继续调整 Playwright 选择器。
- 如果搜索结果不理想，可以根据终端打印出的 query 继续优化检索策略。

## 作业自动作答（新增）

脚本现在会自动识别每一讲的**作业节点**（`leaf_type = 6`），完成：拉取题目 → 解密 → LLM 作答 → 逐题提交。

相关开关（`videoHelper.py` 顶部）：

```python
homework_helper_enabled = True       # 作业总开关
homework_ai_helper_enabled = True    # 是否调用 AI 作答
homework_auto_submit_enabled = False  # 默认关闭；是否自动提交（False 则只识别不提交）
homework_debug_enabled = False       # 打印字体解码表信息
```

### 题目字体解密说明

作业题干和选项在接口返回里是乱码（如 `做宜史即疫西吸总左避`），真实内容靠一个
**随每次请求动态生成**的 TTF 字体渲染。字体里字形名是假的，但字形轮廓与基准字体
Source Han Sans SC / Noto Sans SC 完全一致。

脚本流程：

1. 用基准字体预先算出 `font_index.json`：**字形轮廓 MD5 → 真实汉字**
2. 每次请求作业时，下载该响应配对的字体（`data.font` 字段）
3. 对字体里每个字形计算轮廓 MD5，反查索引得到真实字符
4. 只替换 `xuetangx-com-encrypted-font` span 内的字符，span 外正常文字保持原样

`font_index.json`（约 1.2MB）是运行必需文件，必须与 `videoHelper.py` 放在同一目录。

### 注意事项

- 作业**每题只有一次提交机会**（`max_retry = 1`），提交后不可修改。
- 作业页面启用了反作弊 SDK（`/c27/anti-cheat/`），会检测 webdriver / headless 等特征，
  纯接口提交可能命中其规则，请自行评估风险。
- 支持题型：单选（ProblemType=1）、多选（=2）、投票（=3）、判断（=6）；
  填空（=4）、材料（=10）等会跳过，避免乱提交。
- **投票题也是计分的**（服务端会返回 `is_correct`），不是随便投都能对，AI 照样可能答错。
