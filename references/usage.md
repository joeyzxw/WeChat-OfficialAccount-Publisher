# wxpublish 使用参考

## 配置（新环境一次性）

密钥存放于 Skill 目录之外的 `~/.config/wxpublish/config.json`（权限 600）：

```bash
python3 scripts/wxpublish.py init
# AppID / AppSecret 在终端输入（输入时不显示字符）
```

- AppID：微信开发者平台 developers.weixin.qq.com/platform →
  「我的业务与服务」→ 公众号 → 详情页直接可见（wx 开头）
- AppSecret：同一页面点「生成/重置」→ 管理员微信验证 → 32 位密钥**只显示一次**
- 也支持环境变量 `WECHAT_APPID` / `WECHAT_SECRET` 覆盖

## 封面图约定

提前按微信封面规格生成封面图（**2.35:1，如 900×383**），放进任一位置即可自动上传：

| 优先级 | 位置 | 示例 |
| --- | --- | --- |
| 1 | `--cover` 参数 | `draft 文章.md --cover 封面.png` |
| 2 | Markdown 头部 frontmatter | `cover: 封面.png` |
| 3 | 与文章同名图（同目录） | `文章.md` + `文章.png` |
| 4 | 同目录 `cover.*` | `cover.png` |
| 5 | `covers/` 子目录同名图 | `covers/文章.png` |
| 6 | 正文第一张图（兜底） | `![封面](xxx.png)` |

工具自动解析封面尺寸（无需 Pillow），比例不是 2.35:1 / 1:1 时告警。

## 参数

| 参数 | 说明 |
| --- | --- |
| `--title` | 覆盖标题（默认取第一个 `#` 标题；超 32 字自动截断并告警） |
| `--cover` | 显式指定封面（优先级最高） |
| `--author` | 作者名 |
| `--no-cover` | 跳过封面（发布前需到后台补） |
| `--comment` | 打开评论 |
| `publish --yes` | 跳过 y/N 确认（仅限用户明确授权时） |

## 常见报错

| 现象 | 解决 |
| --- | --- |
| `[40164] IP 不在白名单` | 开发者平台 → 公众号详情页 → IP 白名单，添加本机出口 IP（curl ifconfig.me 查询） |
| `[48001] 接口未授权` | freepublish 一键发布需已认证公众号；未认证到后台草稿箱手动发布，`draft` 不受影响 |
| `[40007] 不合法的 media_id` | 封面须为永久素材 ID，工具已自动处理 |
| 正文图片不显示 | 微信过滤外链图片，工具已自动走 media/uploadimg 上传 |
| `ModuleNotFoundError: markdown` | `pip3 install markdown` |
| UnicodeDecodeError | 文件不是 UTF-8 文本（macOS 替身文件会自动解析；否则检查文件编码） |

## 技术要点（排障参考）

- 微信编辑器不支持 class/外部 CSS：所有样式以内联 style 注入（`STYLES` 字典可换肤）
- 正文图 → `media/uploadimg`（微信域名 URL）；封面 → `material/add_material`（永久素材 ID）
- access_token 缓存于 `~/.config/wxpublish/.token_cache.json`，过期自动刷新
- 标题 ≤32 字、摘要 ≤120 字、正文 <2 万字符（微信限制，超限会被拒稿）
