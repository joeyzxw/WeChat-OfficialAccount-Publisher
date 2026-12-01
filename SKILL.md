---
name: wxpublish
slug: wxpublish
version: 1.0.0
displayName: 公众号排版发布
display_name: 公众号排版发布
display_name_en: WeChat MP Publisher
description: WeChat Official Account (微信公众号) article publishing pipeline: converts Markdown articles into WeChat-styled HTML, pushes drafts to the official account draft box (草稿箱), and supports one-click publish after human review. Use this skill when the user asks to 推送公众号 / 发到草稿箱 / 公众号发布 / 排版推公众号 / wxpublish, or wants to publish a Markdown article to their WeChat Official Account.
description_zh: Markdown 文章自动排版并推送到微信公众号草稿箱，人工审核后一键发布。
description_en: Convert Markdown to WeChat-styled HTML, push drafts to the WeChat Official Account draft box, and publish after human review.
author: joeyzxw
agent_created: true
---

# wxpublish —— Markdown → 公众号草稿箱 → 一键发布

把用户写好的 Markdown 文章自动排版（微信内联样式 HTML），推送至公众号草稿箱，
人工审核后一键发布。脚本：`scripts/wxpublish.py`。

## 安全红线（任何情况下不可违反）

1. **禁止读取或打印密钥**：`~/.config/wxpublish/config.json` 内含 AppID/AppSecret，
   不得用 `cat`/Read/Grep 查看其内容，不得在对话、日志、任何 Skill 文件中输出密钥。
   报错信息中 AppID 只允许显示前 6 位（脚本已内置该行为）。
2. **密钥只经终端交互输入**：首次配置引导用户运行 `init`，由用户在终端自行输入
   AppID/AppSecret，AI 不经对话传递密钥。
3. **发布前必须人工确认**：`publish` 前必须提示用户到公众号后台人工审核草稿，
   得到用户明确确认后才可执行；脚本本身也有 y/N 二次确认。
4. **密钥不随 Skill 迁移**：config.json 位于 Skill 目录之外，导出/分享 Skill 时
   不会包含密钥；新环境需重新 `init`（用户自行输入）。

## 工作流

### 0. 环境检查（新环境首次触发时）

```bash
python3 scripts/wxpublish.py drafts   # 或任意命令，能报"未找到配置"即正常
```

若无配置（未找到配置提示），引导用户运行：

```bash
python3 scripts/wxpublish.py init
```

用户在终端输入 AppID/AppSecret（AppSecret 获取路径：微信开发者平台
developers.weixin.qq.com/platform → 我的业务与服务 → 公众号 → 详情页生成，只显示一次）。
若报 `[40164] IP 不在白名单`，引导用户到开发者平台同一页面的 IP 白名单添加出口 IP。

markdown 库缺失时先 `pip3 install markdown`。

### 1. 预览排版

```bash
python3 scripts/wxpublish.py preview <文章.md>
```

生成 HTML 预览文件（系统临时目录），读取渲染结果向用户确认排版；
用户也可自行打开查看。

### 2. 推送草稿箱

```bash
python3 scripts/wxpublish.py draft <文章.md> [--title 短标题] [--cover 封面图]
```

- 标题默认取 Markdown 第一个 `#` 一级标题；超过 32 字会被微信截断——
  **主动提醒用户**，建议用 `--title` 指定更短的标题。
- 封面自动匹配链（无需传 `--cover`）：`--cover` 参数 >
  frontmatter `cover:` > 与文章同名图 > `cover.*` > `covers/` 同名图 >
  正文第一张图。比例偏离 2.35:1/1:1 时脚本会告警。
- macOS 替身（快捷方式）文件会自动解析为真实路径。
- 执行后向用户报告 media_id，提示其到公众号后台「草稿箱」人工审核。

### 3. 一键发布（人工审核通过后）

```bash
python3 scripts/wxpublish.py publish --latest   # 或 publish <media_id>
```

用户确认审核无误后才执行；脚本自带 y/N 二次确认。发布后轮询状态并打印文章链接。
`[48001]` 表示账号未认证 freepublish 权限——引导用户到后台草稿箱手动点「发布」。

## 命令速查

| 命令 | 作用 |
| --- | --- |
| `init` | 首次配置密钥（终端交互输入） |
| `preview <md>` | 浏览器/文件预览排版 |
| `draft <md>` | 排版 + 上传图片封面 + 推送草稿箱 |
| `drafts` | 列出最近草稿 |
| `publish [media_id\|--latest]` | 一键发布（二次确认） |

详细参数、封面约定、报错对照见 `references/usage.md`。
