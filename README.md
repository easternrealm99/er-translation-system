# ER翻译系统

基于 g0v/OpenTransLive 的本地现场字幕系统，面向 Eastern Realm 的中日英活动。
操作界面采用简体中文；原有 AGPL v3.0 许可、版权与上游 README 保留。

当前已完成原版部署、Gemini 接入、中文录音测试及操作界面中文化。
三语大屏、一键语言轮转、专用语言库和两小时彩排按任务书分阶段推进。

## 本机启动

沿用 `live_server/README.md` 配置 `app/secret/config.toml`，密钥不能提交。
本机 `.env` 使用 `SERVER_PORT=5001`、`ENVIRONMENT=development`。

```sh
# 仓库根目录。源码下载包仅包含已提交文件，不包含密钥和录音。
git archive --format=zip HEAD -o live_server/app/static/er/source.zip
cd live_server
./scripts/compose.sh -f compose.er.yaml up -d
```

打开 http://localhost:5001 ，登录后进入“我的场次”。
本地 SMTP 未配置时，验证码由开发模式输出到服务器日志；实际现场收音仍需浏览器麦克风授权。
“识别引擎”选择 Gemini，翻译语言选择简体中文、日语、英语。中日英混着说时，“演讲语言”保留自动识别；只有整场固定中文时才选择中文（中国大陆）。ER 在自动模式下向 Gemini 提示这三种工作语言，手动选择单一语言时以手动设置为准。连接参数已获 API 接受，混语准确率仍需真实录音及参考文本验证。
`source.zip` 是当前部署版本的源码下载，更新代码并提交后应重新生成；它不能加入版本控制。

## 字幕刷新

ER 部署的临时译文刷新间隔为 0.5 秒，允许 2 字增量触发翻译；上一句定稿尚未完成时，新句预览最多先等 0.5 秒。这些是调度间隔，不是端到端延迟保证。临时字幕与定稿均保留原文校正；更频繁刷新可能增加调用量和预览文字变化。可在 `compose.er.yaml` 中调整 `PARTIAL_INTERVAL_SECS`、`PARTIAL_MIN_DELTA_CHARS`、`PARTIAL_PARK_MAX_SECS`。

## 分段时长

原版一段话最长可持续 25 秒才定稿，观众要等整段说完才看到正式译文。ER 部署在 `compose.er.yaml` 中设 `MAX_SEGMENT_SECS=10`：说满 10 秒后在下一个分句处定稿，没有标点时 15 秒硬切。调得更短出字更快，但每段上下文更少，译文可能更碎。

## 术语与自动关键词

ER 部署设 `AUTO_KEYWORDS_DEFAULT=false`，新场次默认关闭 AI 自动关键词。实测中它把误识别“北京第一中”学成关键词，校正模型随后把另一句也改成了这个词。已在操作台单独设置过的场次保持原设置。

活动前在控制台“关键词”里手工添加并钉选人名、作品名和专业术语（逗号分隔），钉选词会同时传给语音识别。三语固定译法用“术语”导入 JSON，格式如 `[{"zh-Hans-CN":"阴阳五行","ja-JP":"陰陽五行","en-US":"Yin-Yang and the Five Elements"}]`。

## 定稿模型与译文提示

模型和提示词的 ER 设置放在 `live_server/er/models.override.toml`，上游 `models.example.toml` 不改。修改后在 `live_server/` 执行：

```sh
python3 scripts/build_er_models.py
docker restart opentranslive-app
```

生成的 `app/secret/models.toml` 被 git 忽略。当前设置：说话过程中的临时译文用 `gemini-3.5-flash-lite` 先出字，定稿的校正与翻译用 `gemini-3.5-flash`；日文译文不加注音，文言引文用书き下し文。2026-12-02 同一批句子实测：定稿每句约 2.5–3.6 秒，lite 约 1.6–2.0 秒；`gemini-3.8-flash` 每句 5–21 秒，不适合现场。

上游测试 `test_gemini_commits_reason_more_than_partials` 检查原版示例中“定稿与临时用同一模型”，在 ER 的 models.toml 下会如预期失败；验证上游行为时请暂时移开生成的 models.toml。

## 中文界面维护

`app/sites/er/` 使用底座的模板覆盖机制，原始 `app/templates/` 不变。
翻译表在 `app/locales/er-zh-CN.json`，重新生成：

```sh
python3 live_server/scripts/build_er_locale.py
```

首页独立维护；动态按钮计数的语序转换在生成脚本中维护。
不转换用户输入、字幕内容、API 字段、语言代码、服务商名称或版权声明。
与上游合并后需检查生成差异及浏览器行为，特别是显示文案参与状态判断的地方。

## 上游与许可

上游：<https://github.com/g0v/OpenTransLive>。保留原作者 Sean Gau 的版权声明，使用 GNU AGPL v3.0。
原版说明见 [README.upstream.md](README.upstream.md)，完整许可见 [LICENSE](LICENSE)。

当前录音测试已验证三语通路，但 Gemini 翻译出现 HTTP 429 和空译文，尚未通过现场验收。

## Gemini 限流排查

密钥能完成一次翻译，不代表额度足够支持连续字幕。原文校正、各语言翻译和自动关键词提取都会消耗请求额度，临时字幕也会触发调用。
在 [AI Studio 速率限制](https://aistudio.google.com/rate-limit) 核查密钥所属项目、当前模型的 RPM、TPM 和 RPD；额度按项目计算，更换同一项目的密钥不会提高限额。

遇到 HTTP 429 时，同一服务进程中相同凭据和模型的请求共享冷却时间。优先遵守 `Retry-After` 或 Google `RetryInfo`；没有提示时依次等待 5、10、20、40、60 秒。临时字幕、关键词和术语查询在冷却期间快速返回；定稿每次模型调用最多累计等待 10 秒，仍受原有队列超时限制。服务恢复后继续处理新字幕，不会自动补齐此前的空译文。

冷却只能减少无效重试，不能提高云端额度或保证字幕完整、及时。日志仅记录限流状态、等待时间及可用的配额字段；兼容接口可能不返回具体限额。多个服务进程或同项目的不同密钥之间暂不共享冷却状态。

离线验证：在 `live_server/` 执行 `uv run python -m unittest tests.test_provider_rate_limit tests.test_translator_responses tests.test_translation_lanes tests.test_er_simplified tests.test_text_script tests.test_translate_transcription`。
