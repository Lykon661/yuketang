# 更新日志 / 优化说明

## 2026-12-10 浏览器扫码登录，自动填写配置

- 新增 `login.py` / `login.bat`：打开浏览器登录雨课堂，自动读取域名和 `csrftoken` / `sessionid` / `university_id` 写进 `config_local.py`（其他配置原样保留，`raw_cookie` 会清空以免覆盖新值）
- `videoHelper.py` 启动时登录信息为空会自动走登录；运行中登录失效会自动重新登录一次再重来（`auto_login_enabled = False` 可关闭）
- 首次登录后可在命令行直接填写 AI 接口，不用再开记事本
- 免安装版：首次运行不再弹记事本，`check.bat` 缺登录信息时也会引导登录；新增 `login.bat`

## 2026-12-01 降低默认刷课速度

- fast 模式心跳间隔从约 0.4 秒改为 3 秒（新增 `video_fast_interval`），`learning_rate` 默认从 50 降到 30，约 10 倍速，避免服务器频繁返回 429
- 收到 429 时退避更久（5 / 10 / 15 秒，或按 `Retry-After`），刷视频时被限流会自动把心跳间隔翻倍（最多 30 秒）
- 判断题支持勾叉符号选项（√/×、✓/✗、✔/❌、HTML 实体）

## 2026-12-01 Windows 免安装版

📦 发布
- 新增 GitHub Actions 自动打包：推送 `v*` 标签即生成内置 Python 和依赖的 Windows 压缩包并发布到 Releases
- 压缩包自带 `run.bat` / `check.bat` / `install_browser.bat` 和 `使用说明.txt`，首次运行自动生成 `config_local.py`
- 考试浏览器：Playwright 自带 Chromium 不可用时自动改用系统 Edge / Chrome，无需 `playwright install`

## 2026-12-01 稳定性与安全性修复

🔧 修复（会造成实际损失的问题）
- 讨论区：重跑不再重复发帖（本地记录 `discussion_posted.json` + 检查评论区里是否已有自己的评论）；
  默认改为 AI 写原创回复，照抄第一条评论改成可选（`discussion_copy_fallback_enabled`，默认关闭）
- 考试：单选题 AI 给出多个字母时不再一起提交；选项原文匹配命中多个时不提交；AI 给出不存在的选项时不提交
- 考试：读取服务端已答记录失败时不再当成"0 题已答"，整场考试停止自动作答，避免重复作答
- 作业 / 考试：选项字母提取改严格，"A DNA复制" 不会再被解析成 A、D、N；单选给出多个字母时跳过
- Ctrl+C 不再被裸 `except` 吞掉
- `url_root` 末尾缺 `/` 时自动补上

🛡 稳定性
- 登录态失效（401 / 被重定向到登录页）时立即停下并提示，不再空转跑完所有视频
- 重试策略：查询类请求对超时 / 429 / 5xx 重试；作业提交、考试作答、交卷、发帖超时后不重试
- AI 接口：填到 `/v1` 时默认补成 OpenAI 兼容的 `/chat/completions`（MiniMax 域名除外）；AI 请求加重试；去掉 `<think>` 思考内容
- `user_id` 改为解析 JSON，不再用正则截取
- 考试页自动点击：span/div/p 只按完整文字匹配，避免命中整页容器后点错按钮
- 所有请求复用 `requests.Session` 连接
- 心跳被拒时打印警告；讨论发帖检查返回 JSON 里的错误

⚙️ 新增配置
- `video_watch_mode`（`"fast"` / `"realtime"`）、`video_realtime_speed`、`video_heartbeat_interval`
- `user_agent`（默认更新为 Windows Chrome 142，建议换成自己浏览器的）
- `discussion_ai_reply_enabled`、`discussion_copy_fallback_enabled`、`discussion_record_file`

📦 其他
- `requests` 从 2.26.0 升级到 `>=2.32.3`（旧版有已知安全漏洞），升级后需重新 `pip install -r requirements.txt`
- 新增 `tests/test_parsers.py`（21 个解析函数单元测试）
- AI 输出不再显示成"建议\n建议答案："；课程统计加上作业数量

---

> 基线版本：`Lykon661/yuketang`
> 本版针对**雨课堂新版后端**做了系统性适配，并新增「作业自动作答」能力。

---

## 目录

- [TL;DR（可直接粘贴到 GitHub Release）](#tldr可直接粘贴到-github-release)
- [一、必须修复的问题：原版在新后端上跑不通](#一必须修复的问题原版在新后端上跑不通)
- [二、新增功能：作业自动识别 + AI 作答 + 提交](#二新增功能作业自动识别--ai-作答--提交)
- [三、核心技术：作业题目字体解密](#三核心技术作业题目字体解密)
- [四、考试模块修复](#四考试模块修复)
- [五、易用性与健壮性改进](#五易用性与健壮性改进)
- [六、环境与依赖变更](#六环境与依赖变更)
- [七、升级步骤（老用户迁移）](#七升级步骤老用户迁移)
- [八、验证结果](#八验证结果)
- [九、已知限制与风险](#九已知限制与风险)
- [十、发布前必须处理](#十发布前必须处理)

---

## TL;DR（可直接粘贴到 GitHub Release）

```
### 本次更新

适配雨课堂新版后端，修复原版完全无法跑通的问题，并新增作业自动作答。

🔧 修复
- 视频刷课：心跳事件名改为 heartbeat，修正 tp / sq / cp 基准 / d 时长等字段，
  解决服务端"返回 200 但不记账"导致的进度卡死
- 完成判定改用服务端 completed 字段（原版判 rate>0.95 永远达不到，卡在 94.7%）
- 考试判断题：选项 value 为空导致题目被整题跳过，已修复并加入判断词语义匹配
- 考试提交：移除服务端不认的 record 字段（原版全部 errcode 10011 提交失败）
- 异常打印：不再只输出裸的 KeyError 数字，改为带上下文的可读提示

✨ 新增
- 作业（leaf_type=6）自动识别 + AI 作答 + 自动提交
- 作业题目「字体加密」解密能力（字形轮廓指纹匹配，实测 882/882 字形全命中）
- 考试断点续答：读取服务端已答记录，只补未答题，不重复作答
- 可选自动交卷（默认关闭）
- 网络重试（4 次指数退避）+ 单节点失败不中断整门课
- Windows 一键运行 / 自检脚本（run.bat / check.bat / check_config.py）

📦 依赖
- 新增 fonttools
- requirements.txt 已更新

⚠️ 注意
- 作业每题只有一次提交机会，AI 可能答错
- 作业页面存在反作弊 SDK，纯接口提交可能命中其规则
- font_index.json 为运行必需文件，需与 videoHelper.py 同目录
```

---

## 一、必须修复的问题：原版在新后端上跑不通

### 1.1 视频刷课完全失效（表现为无限打印裸数字）

**现象**：运行后控制台不断重复输出

```
中国传统文化绪论，尚未学习，现在开始自动学习
'49020780'
'49020780'
...
```

进度永远不动，`49020780` 实际是视频节点 ID，被 `print(e.__str__())` 打印成了裸的 `KeyError`。

**根因链（共 6 层，全部实测确认）**：

| # | 问题 | 原版 | 修复 |
|---|---|---|---|
| 1 | 心跳事件名 | `et: "loadeddata"` | `et: "heartbeat"`（服务端只统计 heartbeat，其他事件返回 200 但不记账） |
| 2 | `tp` 字段 | `0` | `2.7`（与真实播放器一致） |
| 3 | `sq` 序号 | `for i in range(3)` → 0,1,2 | 从 1 开始。服务端要求 `sq >= 1`，否则整批心跳被拒：`Partial data anomaly: 请确保该值大于或者等于 1` |
| 4 | `cp` 推进基准 | `watch_length` | `max(watch_length, last_point)`。`last_point` 是"上报过的最远位置"，用 `watch_length` 做基准会永远追不上自己上报过的位置，形成死锁 |
| 5 | `cp` 上限 | 卡在 `video_length` | 放宽到 `video_length + 9`。服务端最多允许超出 9 秒，超出报 `cp 10 seconds longer`；卡在 `video_length` 会导致最后几十秒永远补不上 |
| 6 | 完成判定 | `while val <= 0.95` | 检测服务端 `completed` 字段。服务端在约 **94.7%** 就置 `completed=1`，只看 `rate > 0.95` 永远退出不了循环 |

**附带修复**：

- `"d"`（视频时长）原版硬编码 `4976.5`，与实际视频（示例为 816 秒）差 6 倍，改为从进度接口动态读取 `video_length`
- `learning_rate` 从 `4` 改为 `50`：服务端单次心跳最多只记 50 秒，配合该上限可把单个视频从"十几分钟真播"压缩到约 **5 秒**

### 1.2 异常被吞，只打印裸 ID

原代码：

```python
except Exception as e:
    print(e.__str__())      # KeyError('49020780') -> 只显示 '49020780'
```

改为带上下文的提示：

```python
print("[提示] 读不到该视频的历史进度（video_id=49020780），按 0 处理：KeyError '49020780'")
```

### 1.3 网络抖动一次就丢掉整门课进度

**现象**：`ConnectTimeout` 直接抛出，整门课中断，已完成进度全部白跑。

**修复**：

1. 新增 `request_with_retry()`：4 次重试，指数退避（2 / 4 / 6 秒），覆盖心跳、进度、课程结构、课程列表、user_id 等全部关键请求
2. `run_course()` 中每个节点的处理都包进独立 `try/except`，单个视频/讨论/作业失败只打印 `[跳过] xxx 处理失败：...`，继续处理下一个节点

---

## 二、新增功能：作业自动识别 + AI 作答 + 提交

### 2.1 原版为什么识别不到作业

`get_course_learning_items()` 里的过滤条件只有三种类型：

```python
if leaf.get("leaf_type") in (leaf_type["video"], leaf_type["discussion"], leaf_type["exam"]):
```

而作业是 `leaf_type = 6`，**在收集阶段就被过滤掉了**，所以后面的流程完全看不到作业节点。

### 2.2 现在的作业流程

```
识别作业节点 (leaf_type=6)
  → leaf_info 取 content_info.leaf_type_id 作为 exercise_id
  → GET /mooc-api/v1/lms/exercise/get_exercise_list/{exercise_id}/{sku_id}/
  → 解密题目（见第三章）
  → LLM 作答
  → POST /mooc-api/v1/lms/exercise/problem_apply/ 逐题提交
```

提交 payload：

```json
{"classroom_id": 25008396, "problem_id": 36938195, "answer": ["A"]}
```

### 2.3 支持的题型

| ProblemType | 题型 | 是否支持 | answer 格式 |
|---|---|---|---|
| 1 | 单选题 | ✅ | `["A"]` |
| 2 | 多选题 | ✅ | `["A", "C", "D"]` |
| 3 | 投票题 | ✅ | `["A", "B"]`（多选，且**也是计分的**） |
| 6 | 判断题 | ✅ | `["true"]` / `["false"]` |
| 4 | 填空题 | ⏭ 跳过 | — |
| 10 | 材料题 | ⏭ 跳过 | — |

> 抓前端 JS 得到的官方类型映射：`{3: Polling, 4: FillBlank, 10: Material}`

### 2.4 新增开关

```python
homework_helper_enabled = True       # 作业总开关
homework_ai_helper_enabled = True    # 是否调用 AI 作答
homework_auto_submit_enabled = False  # 默认关闭；是否自动提交（False = 只识别不交）
homework_debug_enabled = False       # 打印字体解码表信息
```

---

## 三、核心技术：作业题目字体解密

这是本项目技术含量最高的部分，也是原版完全没有的能力。

### 3.1 现象

作业接口返回的题干和选项是**乱码**：

```
做宜史即疫西吸总左避？          ← 接口返回
中国文化强调什么功能？           ← 浏览器实际显示
```

### 3.2 机制

雨课堂对作业题目做了**字体加密**：

- 每次请求返回一个**动态生成**的 TTF（`exam_font_<hash>.ttf`），并且**与本次的乱码文本成对**
- 字体内部字形名全是假的（`uni5316` 实际画的是「土」，不是「化」）
- 浏览器用该字体渲染时，字形轮廓才是真实汉字

因此：**字体和密文必须来自同一次响应**，混用两次请求的产物会解出另一堆乱码（这是排查时踩过的坑）。

### 3.3 解密方案

字形轮廓与基准字体 **完全一致**（雨课堂用的是 Source Han Sans SC VF，与 Google 的 Noto Sans SC 同源），因此可以用轮廓指纹反查：

```
1. 离线预计算（一次性）
   基准字体 Noto Sans SC VF
     → 对每个字形提取轮廓点序列
     → MD5 指纹
     → 建立「轮廓MD5 → 真实汉字」索引
     → 落地 font_index.json（约 1.2 MB / 30352 条）

2. 运行时（每次作业）
   下载响应配对的 TTF
     → 遍历 cmap，逐字形算轮廓 MD5
     → 反查 font_index.json
     → 得到 {密文字符: 真实字符}

3. 文本还原
   只替换 <span class="xuetangx-com-encrypted-font"> 内的字符
   span 外的正常文字（如「厚」）原样保留，避免误伤
```

### 3.4 实测效果

```
待解字体 882 个字符 -> 成功解码 882，未命中 0
```

字体解码后 AI 拿到的就是正常题目，作答质量完全不一样。

> `font_index.json` 是**运行必需文件**，必须与 `videoHelper.py` 放在同一目录。

---

## 四、考试模块修复

### 4.1 判断题永远答不出来（12/50 题全军覆没）

**现象**：一份 50 题的期末试卷，只有判断题（Judgement）全部失败。

**根因**：考试接口里判断题的选项长这样——

```json
[{"key": "true", "value": ""}, {"key": "false", "value": ""}]
```

`value` 是**空字符串**。原版 `extract_problem_options()` 中有：

```python
if not option_text:
    continue          # ← 两个选项全被丢弃
```

于是判断题被判定为「没有选项」，`match_answer_to_options()` 直接返回空 → 跳过。

**修复**：

1. 选项文本为空但 key 为 `true`/`false` 时，合成显示文本「正确 / 错误」
2. `match_answer_to_options()` 新增判断题专用分支，按语义直接映射：

| AI 输出 | 提交值 |
|---|---|
| 对 / 正确 / true / √ / ✓ / 是 / 不错 | `["true"]` |
| 错 / 错误 / 不正确 / false / × / 否 | `["false"]` |

### 4.2 所有答案提交失败：`errcode 10011`

**现象**：修好判断题选项后，12 题都能识别能作答，但提交全部返回 `errcode 10011`。

**根因**：原版提交 payload 里带了 `record` 字段：

```python
payload = {
    "exam_id": exam_id,
    "record": list(answered_problem_ids),   # ← 服务端不认这个字段
    "results": [...]
}
```

考试前端本身**根本不传** `record`。移除后立刻成功：

```json
{"errcode": 0, "errmsg": "", "data": {}}
```

### 4.3 新增：断点续答

**问题**：考试每题只有一次机会，如果中途中断（网络、手动停止），重跑时原版会从第 1 题重新作答，可能重复提交浪费机会。

**方案**：读取服务端已答记录

```
GET /exam_room/cache_results?exam_id={exam_id}
→ {"data": {"results": [{"problem_id": ..., "result": [...], "time": ...}]}}
```

- 已答题自动跳过，只补未答题
- 中断后重跑可以安全续答

### 4.4 新增：自动交卷（默认关闭）

抓取考试前端真实请求得到 payload 结构（注意**不带 `exam_id`**）：

```json
{
  "results": [
    {"problem_id": 100501900, "result": ["D"], "time": 1796100259800,
     "showAnswer": "", "isAnswered": true, "isSave": true}
  ]
}
```

提交到 `POST /exam_room/submit_paper`。

新增开关（**默认关闭**，因为交卷不可逆）：

```python
exam_auto_submit_paper_enabled = False
```

---

## 五、易用性与健壮性改进

| 改动 | 说明 |
|---|---|
| **新增 `config_local.py` 私有配置分离** | 凭证不再写在 `videoHelper.py` 里，而是放到 `config_local.py`（已在 `.gitignore` 中忽略）。脚本启动时自动 `from config_local import *` 覆盖同名配置项，从机制上杜绝「`git add -A` 把 cookie 提交上去」。附带 `config_local.example.py` 模板 |
| 新增 `raw_cookie` | 只需把浏览器 F12 → Network → 任意请求的整条 `Cookie` 头粘进来，脚本自动解析出 `csrftoken` / `sessionid` / `university_id`，不用再逐个找 cookie。缺项时会打印实际出现的 cookie 名帮助排查 |
| 新增 `run.bat` | Windows 双击运行。**纯 ASCII 编写**——中文写在 .bat 里会被 cmd 按 GBK 解析，字节里的 `)` 会提前闭合 `if (...)` 代码块，报出 `']' 不是内部或外部命令` 这类莫名其妙的错误 |
| 新增 `check.bat` / `check_config.py` | 三步自检：① 配置格式 ② 登录态是否有效 ③ 能否拉到课程列表。cookie 打码输出（只露头尾），出错可直接截图求助 |
| 异常信息可读化 | 所有 `print(e.__str__())` 改为带 video_id / 节点名 / 异常类型的提示 |
| README 增补 | 补充作业模块、字体解密原理、考试修复说明、风险提示 |

---

## 六、环境与依赖变更

### 6.1 requirements.txt

```diff
 requests==2.26.0
 playwright>=1.40.0
+fonttools>=4.40.0
```

### 6.2 LLM 接口适配

原版 `build_study_helper_request_url()` 对 `/v1` 结尾的地址会自动拼 MiniMax 专用路径 `/text/chatcompletion_v2`：

```python
if lower_url.endswith("/v1"):
    return normalized_url + "/text/chatcompletion_v2"
```

使用 **DeepSeek / OpenAI 兼容接口**时，必须填完整地址，否则会被拼错：

```python
study_helper_api_url = "https://api.deepseek.com/v1/chat/completions"   # 完整地址
study_helper_model   = "deepseek-chat"
```

### 6.3 搜索增强

没有 Tavily key 时建议关闭，避免时效题走检索报错：

```python
search_helper_enabled = False
```

---

## 七、升级步骤（老用户迁移）

```bash
# 1. 拉取更新
git pull

# 2. 安装新依赖
pip install -r requirements.txt

# 3. 确认 font_index.json 存在（约 1.2MB）
ls font_index.json

# 4. 重新填配置（配置项有新增）
#    - videoHelper.py 顶部：cookie / url_root / AI 配置 / 作业与考试开关
#    - learning_rate 默认值从 4 变成 50（服务端单次心跳上限）
#    - 新增 exam_auto_submit_paper_enabled（默认 False）

# 5. 先自检再跑
python check_config.py    # 或双击 check.bat
python videoHelper.py     # 或双击 run.bat
```

---

## 八、验证结果

在《中国传统文化》（32 讲 / 97 个学习单元）上完成端到端验证：

| 模块 | 验证结果 |
|---|---|
| 视频刷课 | 单个视频约 5 秒刷到 `completed=1`，已完成的自动跳过 |
| 作业 | 32 个作业节点、63 道题全部提交成功（含单选 16 / 判断 13 / 投票 27 / 多选 7） |
| 作业字体解密 | 882 / 882 字形全部命中，0 失败 |
| 考试 | 50 题全部作答（单选 15 / 多选 11 / 判断 12 / 投票 12），判断题修复后可正常提交 |

---

## 九、已知限制与风险

1. **作业每题只有一次提交机会**（`max_retry = 1`），提交后不可修改，AI 答错就是答错。
2. **作业页面有反作弊 SDK**（`/c27/anti-cheat/`），会检测 `webdriver`、`headless UA` 等特征，
   纯接口提交也可能命中 `submission.success-without-ui.multiple` 规则，存在被标记的风险。
3. **投票题也计分**：服务端会返回 `is_correct`，不是"随便投都对"。
4. **字体索引依赖基准字体同源**：如果雨课堂更换加密字体（不再是 Source Han Sans / Noto Sans 同源），
   需要重新生成 `font_index.json`。
5. **强依赖网页结构**：考试按钮文案、章节结构、接口字段一旦变更，需要相应调整选择器与字段解析。
6. `sessionid` 会过期（几小时到几天），过期后表现为 `被重定向到 login` 或 `获取不了 user_id`，
   重新抓一次 cookie 即可，不是脚本故障。

---

## 十、发布前必须处理

本版本已做**私有配置分离**，仓库内的 `videoHelper.py` 不含任何凭证：

- 凭证统一从 `config_local.py` 读取（该文件已在 `.gitignore` 中）
- 仓库只提交模板 `config_local.example.py`

发布前仍建议再自查一遍：

```bash
git grep -n "sk-"                    # 确认没有 API Key 泄漏
git grep -n "sessionid=[A-Za-z0-9]"  # 确认没有会话凭证泄漏
git diff --cached                    # 提交前最后看一眼
git status --short                   # config_local.py 应显示为 ignored
```

如果历史上曾经提交过真实凭证，**立即轮换**（重新登录雨课堂 / 重置 API Key），
仅删除文件不够——历史提交里仍然能翻出来。
