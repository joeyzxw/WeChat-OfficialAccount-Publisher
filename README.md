# WeChat-OfficialAccount-Publisher

> Markdown 写稿 → 自动排版 → 推送微信公众号草稿箱 → 人工审核 → 一键发布

一个可嵌入任意 AI Agent（WorkBuddy / Claude Code / Cursor 等）的 Skill + CLI 工具：
把 Markdown 文章自动转换成**微信认可的内联样式 HTML**，推送到公众号草稿箱，
人工在后台审核后一键发布。全程保留人工审核环节，AI 不会未经确认直接发布。

## 为什么做这个

公众号排版复制粘贴就丢样式；正文图外链会被微信过滤；封面必须是永久素材 ID。
这个工具把「写稿 → 排版 → 上传图片/封面 → 推草稿箱」压缩成一条命令。

## 工作流

```
写稿(.md) ──► preview 预览排版 ──► draft 推送草稿箱 ──► 后台人工审核 ──► publish 一键发布
```

## 快速开始

### 1. 一键安装（推荐）

```bash
curl -fsSL https://raw.githubusercontent.com/joeyzxw/WeChat-OfficialAccount-Publisher/main/install.sh | bash
```

自动检测 Agent 环境（WorkBuddy / Claude Code / Cursor / Codex），
clone 到对应的 skills 目录，并安装 Python 依赖。

指定安装目录：`bash install.sh --dir ~/.claude/skills`（或环境变量 `INSTALL_DIR`）；
重装加 `--force`。

<details>
<summary>手动安装（不想用脚本的话）</summary>

```bash
git clone https://github.com/joeyzxw/WeChat-OfficialAccount-Publisher.git
cp -r WeChat-OfficialAccount-Publisher/wxpublish ~/.workbuddy/skills/   # 或你的 skills 目录
pip3 install markdown
```

</details>

### 2. 配置密钥（每个用户用自己的公众号凭证）

```bash
python3 scripts/wxpublish.py init
```

- AppID / AppSecret 在**终端交互输入**，不经过任何 AI 对话
- 获取路径：微信开发者平台 developers.weixin.qq.com/platform →
  「我的业务与服务」→ 公众号 → 详情页（AppSecret 只显示一次）
- 密钥保存在 `~/.config/wxpublish/config.json`（Skill 目录之外，**不随本仓库分发**）

### 3. 使用

```bash
# 预览排版
python3 scripts/wxpublish.py preview 我的文章.md

# 推送草稿箱（封面自动匹配，见下）
python3 scripts/wxpublish.py draft 我的文章.md --title "短标题"

# 后台审核无误后一键发布（自带 y/N 二次确认）
python3 scripts/wxpublish.py publish --latest
```

## 能力清单

- **排版**：微信内联样式 HTML（标题/加粗/删除线/列表/引用/代码块/表格/图片），`STYLES` 字典可换肤
- **封面自动匹配**：`--cover` > frontmatter `cover:` > 与文章同名图 > `cover.*` > `covers/` 同名图 > 正文首图；自动解析尺寸，比例偏离 2.35:1/1:1 时告警
- **图片自动上传**：正文图走 `media/uploadimg`，封面走 `material/add_material`（微信 API 硬性要求，工具已处理）
- **安全设计**：密钥物理隔离、发布前人工确认、报错只显示 AppID 前 6 位

## 作为 Skill 使用（WorkBuddy）

把整个目录放入 `~/.workbuddy/skills/`，对话中说「推送公众号」即自动激活。
`SKILL.md` 内置安全红线，约束 AI 行为：禁止读取密钥、发布前必须人工确认。

## 安全说明（重要）

- 本仓库**不含任何密钥**——config.json 位于 Skill 目录之外
- 每位用户需用自己的公众号凭证运行 `init`
- `publish` 默认 y/N 二次确认，AI Agent 场景下还要求用户后台审核后才能执行

## 常见问题

| 现象 | 解决 |
| --- | --- |
| `[40164] IP 不在白名单` | 开发者平台 → 公众号详情页 → IP 白名单，添加出口 IP |
| `[48001] 接口未授权` | freepublish 需已认证公众号；未认证到后台手动发布，`draft` 不受影响 |
| `ModuleNotFoundError: markdown` | `pip3 install markdown` |

完整参数与封面约定见 `references/usage.md`。

## License

MIT
