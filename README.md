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
“识别引擎”选择 Gemini，“演讲语言”选择中文（中国大陆），翻译语言选择简体中文、日语、英语。
`source.zip` 是当前部署版本的源码下载，更新代码并提交后应重新生成；它不能加入版本控制。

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
