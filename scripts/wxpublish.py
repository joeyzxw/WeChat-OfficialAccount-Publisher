#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
wxpublish —— Markdown 公众号自动排版 & 草稿箱推送 & 一键发布 CLI

工作流:
  1. preview  浏览器预览排版效果（人工把关排版）
  2. draft    排版 + 上传图片 + 推送到公众号草稿箱
  3. publish  人工审核后一键提交发布（freepublish）

用法:
  python3 wxpublish.py init                    # 首次配置 AppID / AppSecret
  python3 wxpublish.py preview 文章.md          # 浏览器预览排版
  python3 wxpublish.py draft 文章.md            # 推送到草稿箱
  python3 wxpublish.py drafts                   # 列出最近草稿
  python3 wxpublish.py publish --latest         # 一键发布（会二次确认）
"""

import argparse
import json
import re
import sys
import tempfile
import time
import uuid
import webbrowser
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = "https://api.weixin.qq.com/cgi-bin"
# 密钥与 token 缓存存放在 Skill 目录之外（防泄漏），新环境首次使用需先跑 init
CONFIG_DIR = Path.home() / ".config" / "wxpublish"
CONFIG_PATH = CONFIG_DIR / "config.json"
TOKEN_PATH = CONFIG_DIR / ".token_cache.json"

# ---------------- 微信内联样式主题（微信不支持 class/CSS 文件，必须内联） ----------------
SECTION_STYLE = (
    "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Helvetica Neue',"
    "Helvetica,Arial,sans-serif;font-size:16px;line-height:1.75;color:#3f3f3f;"
    "letter-spacing:.3px;word-break:break-word;"
)
STYLES = {
    "h1": "margin:1.6em 0 .8em;font-size:22px;font-weight:700;line-height:1.4;color:#1a1a1a;",
    "h2": "margin:1.5em 0 .7em;font-size:19px;font-weight:700;line-height:1.45;color:#1a1a1a;",
    "h3": "margin:1.4em 0 .6em;font-size:17px;font-weight:700;line-height:1.5;color:#222;",
    "h4": "margin:1.3em 0 .6em;font-size:16px;font-weight:700;color:#333;",
    "h5": "margin:1.2em 0 .5em;font-size:15px;font-weight:700;color:#333;",
    "h6": "margin:1.2em 0 .5em;font-size:14px;font-weight:700;color:#666;",
    "p": "margin:0 0 1em;",
    "blockquote": "margin:1.2em 0;padding:12px 16px;border-left:4px solid #d9d9d9;"
                  "background:#f7f7f7;color:#666;border-radius:0 6px 6px 0;",
    "strong": "font-weight:700;color:#1a1a1a;",
    "b": "font-weight:700;color:#1a1a1a;",
    "em": "font-style:italic;",
    "del": "text-decoration:line-through;color:#999;",
    "code": "font-family:Menlo,Consolas,'Courier New',monospace;font-size:13px;"
            "background:#f2f2f2;color:#c7254e;padding:2px 5px;border-radius:4px;",
    "pre": "background:#f6f6f6;padding:14px;border-radius:8px;overflow-x:auto;"
           "font-size:13px;line-height:1.6;margin:1em 0;",
    "table": "width:100%;border-collapse:collapse;font-size:14px;margin:1em 0;",
    "th": "border:1px solid #ddd;padding:8px 10px;background:#fafafa;font-weight:600;",
    "td": "border:1px solid #ddd;padding:8px 10px;",
    "img": "max-width:100%;height:auto;display:block;margin:1em auto;border-radius:6px;",
    "a": "color:#576b95;text-decoration:none;",
    "ul": "margin:.6em 0;padding-left:1.8em;",
    "ol": "margin:.6em 0;padding-left:1.8em;",
    "li": "margin:.35em 0;",
    "hr": "border:none;border-top:1px solid #e5e5e5;margin:1.8em 0;",
}


def die(msg: str, code: int = 1):
    print(f"\n✗ {msg}", file=sys.stderr)
    sys.exit(code)


# ---------------- 配置 ----------------
def load_config():
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if cfg.get("appid") and cfg.get("secret"):
            return cfg
    env_appid = os_environ("WECHAT_APPID")
    env_secret = os_environ("WECHAT_SECRET")
    if env_appid and env_secret:
        return {"appid": env_appid, "secret": env_secret}
    die("未找到配置：请先运行 `python3 wxpublish.py init`，"
        "或设置环境变量 WECHAT_APPID / WECHAT_SECRET")


def os_environ(name):
    import os
    return os.environ.get(name)


def cmd_init(args):
    print("== wxpublish 初始化配置 ==")
    print("AppID/AppSecret 已迁移到「微信开发者平台」developers.weixin.qq.com/platform")
    print("（2025 年 12 月起，公众号后台的「基本配置」已不可用）\n")
    appid = input("AppID: ").strip()
    secret = input("AppSecret（输入后仅保存在本地 config.json）: ").strip()
    if not appid or not secret:
        die("AppID / AppSecret 不能为空")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps({"appid": appid, "secret": secret},
                                      ensure_ascii=False, indent=2), encoding="utf-8")
    CONFIG_PATH.chmod(0o600)
    print(f"\n✓ 配置已保存到 {CONFIG_PATH}（Skill 目录之外，不会随 Skill 导出）")
    print("正在验证 access_token ...")
    token = get_access_token(force=True)
    print(f"✓ 连接成功（token 前 8 位: {token[:8]}...），可以开始使用了")


# ---------------- HTTP ----------------
def http_json(url, payload=None, method="POST", timeout=20):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = Request(url, data=data, headers=headers, method=method)
    with urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def api(path, payload=None, method="POST", token=None, retry_on_token_error=True):
    url = f"{BASE}/{path}?access_token={token}"
    resp = http_json(url, payload, method)
    if resp.get("errcode", 0) in (40001, 42001) and retry_on_token_error:
        get_access_token(force=True)
        return api(path, payload, method, token=get_access_token(), retry_on_token_error=False)
    if resp.get("errcode", 0) != 0:
        die(f"接口 {path} 失败: [{resp.get('errcode')}] {resp.get('errmsg')}")
    return resp


def get_access_token(force=False):
    if not force and TOKEN_PATH.exists():
        try:
            c = json.loads(TOKEN_PATH.read_text(encoding="utf-8"))
            if c.get("expires_at", 0) > time.time() + 120:
                return c["token"]
        except Exception:
            pass
    cfg = load_config()
    url = (f"{BASE}/token?grant_type=client_credential"
           f"&appid={cfg['appid']}&secret={cfg['secret']}")
    resp = http_json(url, method="GET")
    if "access_token" not in resp:
        code = resp.get("errcode")
        hint = ""
        if code == 40164:
            hint = "（出口 IP 不在白名单：请到 微信开发者平台 → 公众号详情页 → IP 白名单 添加本机出口 IP）"
        die(f"获取 access_token 失败: [{code}] {resp.get('errmsg')} {hint}")
    token = resp["access_token"]
    TOKEN_PATH.write_text(json.dumps(
        {"token": token, "expires_at": time.time() + resp.get("expires_in", 7200)}), encoding="utf-8")
    return token


def http_upload(url, field, filepath):
    boundary = "----WxBoundary" + uuid.uuid4().hex
    fname = Path(filepath).name
    with open(filepath, "rb") as f:
        data = f.read()
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field}"; filename="{fname}"\r\n'.encode(),
        b"Content-Type: application/octet-stream\r\n\r\n",
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    req = Request(url, data=body,
                  headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def upload_cover(token, path):
    resp = http_upload(f"{BASE}/material/add_material?access_token={token}&type=image",
                       "media", path)
    if "media_id" not in resp:
        die(f"封面图上传失败: {resp}")
    return resp["media_id"]


def upload_inline_image(token, path):
    """正文图片必须走 uploadimg，返回可直接写进 <img src> 的微信域名 URL"""
    resp = http_upload(f"{BASE}/media/uploadimg?access_token={token}", "media", path)
    if "url" not in resp:
        die(f"正文图片上传失败: {resp}")
    return resp["url"]


# ---------------- Markdown → 微信内联样式 HTML ----------------
class Inliner(HTMLParser):
    """把 markdown 库产出的 HTML 逐标签加上内联 style（微信只认内联样式）"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def _emit(self, tag, attrs, closing=False):
        ad = dict(attrs)
        style = STYLES.get(tag)
        if style and not closing:
            existing = ad.get("style", "")
            ad["style"] = (existing + ";" + style) if existing else style
        astr = "".join(f' {k}="{v}"' for k, v in ad.items() if v is not None)
        self.parts.append(f"</{tag}>" if closing else f"<{tag}{astr}>")

    def handle_starttag(self, tag, attrs):
        self._emit(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self._emit(tag, attrs)
        self._emit(tag, attrs, closing=True)

    def handle_endtag(self, tag):
        self._emit(tag, [], closing=True)

    def handle_data(self, data):
        self.parts.append(data)


def render_markdown(md_text):
    try:
        import markdown as md_lib
    except ImportError:
        die("缺少 markdown 库，请先运行: pip3 install markdown")
    md_text = re.sub(r"~~(.+?)~~", r"<del>\1</del>", md_text)  # 删除线
    html = md_lib.markdown(md_text, extensions=["tables", "fenced_code", "sane_lists"])
    inliner = Inliner()
    inliner.feed(html)
    inliner.close()
    body = "".join(inliner.parts)
    return f'<section style="{SECTION_STYLE}">{body}</section>'


# ---------------- 文章元信息 ----------------
def extract_title(md_text, default):
    m = re.search(r"^#\s+(.+?)\s*$", md_text, re.M)
    title = m.group(1).strip() if m else default
    if len(title) > 32:
        print(f"⚠ 标题超过 32 字将被截断: {title[:40]}...")
        title = title[:32]
    return title


def extract_digest(md_text, limit=120):
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md_text)      # 图片
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)        # 链接
    t = re.sub(r"```.*?```", "", t, flags=re.S)           # 代码块
    t = re.sub(r"`([^`]*)`", r"\1", t)                    # 行内代码
    t = re.sub(r"[#>*_~\-]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:limit]


IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def _first_existing(parent, stem):
    """在 parent 下按扩展名大小写查找 stem.png / stem.jpg ..."""
    for e in IMG_EXTS:
        for name in (stem + e, stem + e.upper()):
            p = Path(parent) / name
            if p.exists():
                return p
    return None


def parse_frontmatter(md_text):
    """解析简单 frontmatter（cover: xxx），不依赖 yaml 库"""
    fm = {}
    m = re.match(r"^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", md_text, re.S)
    if not m:
        return fm
    for line in m.group(1).splitlines():
        kv = re.match(r"([A-Za-z_][\w-]*)\s*:\s*(.+)", line.strip())
        if kv:
            fm[kv.group(1)] = kv.group(2).strip().strip('"').strip("'")
    return fm


def image_size(path):
    """解析 PNG/JPEG/GIF/WebP 文件头获取宽高（无需 Pillow）"""
    import struct
    with open(path, "rb") as f:
        head = f.read(64)
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        return struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a") and len(head) >= 10:
        return struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP" and head[12:16] == b"VP8X":
        w = int.from_bytes(head[24:27], "little") + 1
        h = int.from_bytes(head[27:30], "little") + 1
        return w, h
    if head[:2] == b"\xff\xd8":  # JPEG 逐段扫描 SOF
        with open(path, "rb") as f:
            f.seek(2)
            while True:
                marker = f.read(2)
                if len(marker) < 2 or marker[0] != 0xFF:
                    return None
                if 0xC0 <= marker[1] <= 0xCF and marker[1] not in (0xC4, 0xC8, 0xCC):
                    f.read(3)  # 段长度 + 精度
                    dims = f.read(4)
                    if len(dims) < 4:
                        return None
                    h, w = struct.unpack(">HH", dims)
                    return w, h
                seg_len = f.read(2)
                if len(seg_len) < 2 or seg_len == b"\x00\x00":
                    return None
                f.seek(struct.unpack(">H", seg_len)[0] - 2, 1)
    return None


def check_cover_ratio(path):
    """微信信息流封面建议 2.35:1（如 900×383），比例偏差大时警告"""
    size = image_size(path)
    if not size:
        return
    w, h = size
    ratio = w / h
    if abs(ratio - 2.35) > 0.2 and abs(ratio - 1.0) > 0.05:
        print(f"⚠ 封面为 {w}×{h}（约 {ratio:.2f}:1），微信信息流建议 2.35:1"
              f"（如 900×383），当前比例会被裁切显示")


def resolve_cover(md_path, md_text, cover_arg, fm):
    """封面解析优先级: --cover > frontmatter > 同名图 > cover.* > covers/同名 > 正文首图"""
    if cover_arg:
        p = Path(cover_arg)
        if not p.exists():
            die(f"封面图不存在: {p}")
        return p

    parent = md_path.parent
    fm_cover = fm.get("cover")
    if fm_cover:
        p = Path(fm_cover)
        if not p.is_absolute():
            p = parent / p
        if p.exists():
            print(f"· frontmatter 指定封面: {p.name}")
            check_cover_ratio(p)
            return p

    stem = md_path.stem
    for cand in (_first_existing(parent, stem),                       # 同名: 文章.png
                 _first_existing(parent, "cover"),                      # 通用: cover.png
                 _first_existing(parent / "covers", stem)):             # covers/文章.png
        if cand:
            print(f"· 自动匹配封面: {cand.relative_to(parent.parent) if cand.is_relative_to(parent) else cand.name}")
            check_cover_ratio(cand)
            return cand

    m = re.search(r"!\[[^\]]*\]\(([^)]+)\)", md_text)
    if m:
        cand = (parent / m.group(1)).resolve()
        if cand.exists():
            print(f"· 未找到约定封面，自动使用正文第一张图: {cand.name}")
            return cand
    return None


def upload_inline_images(token, html, md_dir):
    """把 HTML 里的本地图片替换成微信域名 URL（外链图会被微信过滤）"""

    def repl(m):
        attrs = m.group(0)
        src = m.group(1)
        p = Path(src)
        if p.exists() or (md_dir / src).exists():
            path = p if p.exists() else (md_dir / src).resolve()
            url = upload_inline_image(token, path)
            print(f"· 正文图片已上传: {Path(path).name}")
            return attrs.replace(f'src="{src}"', f'src="{url}"')
        return attrs

    return re.sub(r'<img ([^>]*?)src="([^"]+)"([^>]*)>', repl, html)


# ---------------- 命令 ----------------
def resolve_alias(path):
    """macOS 替身/快捷方式（bookmark）解析为真实文件路径"""
    import subprocess
    try:
        with open(path, "rb") as f:
            if f.read(8) != b"bookmark":
                return path
    except OSError:
        return path
    try:
        out = subprocess.run(
            ["osascript", "-e",
             f'tell application "Finder" to get POSIX path of (original item of (POSIX file "{path}"))'],
            capture_output=True, text=True, timeout=10)
        real = out.stdout.strip()
        if real and Path(real).exists():
            print(f"· 检测到替身文件，已解析为真实文件: {Path(real).name}")
            return Path(real)
    except Exception:
        pass
    die(f"{path} 是 macOS 替身（快捷方式）文件，无法解析其目标。\n"
        f"请在编辑器中打开真实文件后另存为 .md，或直接提供真实文件路径")


def cmd_preview(args):
    md_path = resolve_alias(Path(args.file))
    if not md_path.exists():
        die(f"文件不存在: {md_path}")
    md_text = md_path.read_text(encoding="utf-8")
    title = extract_title(md_text, md_path.stem)
    html = render_markdown(md_text)
    out_dir = Path(tempfile.gettempdir()) / "wxpublish_preview"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"preview_{md_path.stem}.html"
    out.write_text(
        f"<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{title}</title></head><body style='max-width:680px;margin:0 auto;padding:24px;'>"
        f"{html}</body></html>", encoding="utf-8")
    print(f"✓ 排版预览已生成: {out}")
    print("检查排版无误后执行 `draft` 推送草稿箱")


def cmd_draft(args):
    md_path = resolve_alias(Path(args.file))
    if not md_path.exists():
        die(f"文件不存在: {md_path}")
    md_text = md_path.read_text(encoding="utf-8")
    title = args.title if args.title else extract_title(md_text, md_path.stem)
    if args.title and len(args.title) > 32:
        print(f"⚠ 标题超过 32 字将被截断: {args.title[:40]}...")
        title = args.title[:32]
    digest = extract_digest(md_text)
    author = args.author
    fm = parse_frontmatter(md_text)

    token = get_access_token()
    html = render_markdown(md_text)
    html = upload_inline_images(token, html, md_path.parent)

    thumb = ""
    cover = resolve_cover(md_path, md_text, args.cover, fm)
    if cover:
        thumb = upload_cover(token, cover)
        print(f"· 封面已上传到公众号素材库（永久素材）: {cover.name}")
    elif not args.no_cover:
        die("未找到封面图：请用 --cover 指定，或 --no-cover 跳过（发布前需到后台补封面）")

    article = {
        "article_type": "news",
        "title": title,
        "author": author,
        "digest": digest,
        "content": html,
        "thumb_media_id": thumb,
        "need_open_comment": 1 if args.comment else 0,
        "only_fans_can_comment": 0,
    }
    resp = api("draft/add", {"articles": [article]}, token=token)
    print(f"\n✓ 已推送到草稿箱！media_id: {resp['media_id']}")
    print(f"  标题: {title}")
    print("  下一步：到公众号后台「草稿箱」人工审核，")
    print("  确认无误后运行 `python3 wxpublish.py publish --latest` 一键发布")


def cmd_drafts(args):
    token = get_access_token()
    resp = api("draft/batchget", {"offset": 0, "count": 10, "no_content": 1}, token=token)
    items = resp.get("item", [])
    if not items:
        print("草稿箱为空")
        return
    print(f"{'#':<3}{'标题':<40}{'更新时间'}")
    for i, it in enumerate(items, 1):
        t = time.strftime("%Y-%m-%d %H:%M", time.localtime(it.get("update_time", 0)))
        print(f"{i:<4}{(it.get('content', {}).get('news_item', [{}])[0].get('title') or '(无标题)'):<42}{t}")
        print(f"     media_id: {it.get('media_id')}")
    print("\n用 `publish <序号|media_id>` 发布对应草稿")


def cmd_publish(args):
    token = get_access_token()
    media_id = args.media_id
    if not media_id:
        resp = api("draft/batchget", {"offset": 0, "count": 10, "no_content": 1}, token=token)
        items = resp.get("item", [])
        if not items:
            die("草稿箱为空，没有可发布的草稿")
        if args.latest:
            pick = items[0]
        else:
            print("最近草稿：")
            for i, it in enumerate(items, 1):
                title = (it.get("content", {}).get("news_item", [{}])[0].get("title")
                         or "(无标题)")
                print(f"  {i}. {title}")
            choice = input(f"选择要发布的草稿序号（回车=最新一篇）: ").strip()
            pick = items[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= len(items) else None
            if pick is None:
                die("无效选择")
        media_id = pick["media_id"]

    if not args.yes:
        ans = input(f"\n确认发布草稿 {media_id} ？公众号将立即上线文章 [y/N]: ").strip().lower()
        if ans not in ("y", "yes"):
            print("已取消")
            return

    resp = api("freepublish/submit", {"media_id": media_id}, token=token)
    publish_id = resp.get("publish_id")
    print(f"✓ 发布任务已提交 publish_id={publish_id}，正在查询发布状态 ...")

    article_url = None
    for _ in range(8):
        st = api("freepublish/get", {"publish_id": publish_id}, token=token)
        status = st.get("publish_status")
        if status == 0:
            try:
                article_url = st["article_detail"]["item"][0]["article_url"]
            except Exception:
                pass
            print(f"✓ 发布成功！文章链接: {article_url or '(见公众号后台发表记录)'}")
            return
        if status != 1:
            die(f"发布失败（status={status}）：请到公众号后台「发表记录」查看原因")
        time.sleep(5)
    print("⚠ 状态长时间未确认，请到公众号后台「发表记录」核对 publish_id=" + str(publish_id))


def main():
    parser = argparse.ArgumentParser(prog="wxpublish", description="Markdown → 公众号草稿箱 → 一键发布")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="配置 AppID / AppSecret")

    p_prev = sub.add_parser("preview", help="浏览器预览排版效果")
    p_prev.add_argument("file", help="Markdown 文件路径")

    p_draft = sub.add_parser("draft", help="排版并推送到草稿箱")
    p_draft.add_argument("file", help="Markdown 文件路径")
    p_draft.add_argument("--title", help="覆盖标题（默认取第一个 # 标题）")
    p_draft.add_argument("--cover", help="封面图路径（默认取正文第一张图）")
    p_draft.add_argument("--author", help="作者名（公众号后台显示的作者）")
    p_draft.add_argument("--no-cover", help="跳过封面（发布前需到后台补封面）")
    p_draft.add_argument("--comment", help="打开评论", action="store_true")

    sub.add_parser("drafts", help="列出最近草稿")

    p_pub = sub.add_parser("publish", help="一键发布草稿（会二次确认）")
    p_pub.add_argument("media_id", nargs="?", help="草稿 media_id")
    p_pub.add_argument("--latest", help="发布最新一篇草稿", action="store_true")
    p_pub.add_argument("--yes", help="跳过确认直接发布", action="store_true")

    args = parser.parse_args()
    {"init": cmd_init, "preview": cmd_preview, "draft": cmd_draft,
     "drafts": cmd_drafts, "publish": cmd_publish}[args.cmd](args)


if __name__ == "__main__":
    main()
