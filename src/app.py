# -*- coding: utf-8 -*-
"""
代沟桥 · 长辈版  ——  桌面主程序

给中年、长辈用的一个小软件：把年轻人嘴里的新词、新事物，
用能接受、不别扭的说法讲明白。

  * 不联网也能用：本机词库就放在包体里，断网照样查
  * 联网由用户自己决定：开关一关，一个网络请求都不发
  * 打开联网：可实时查新词、看此刻的热搜与热门视频，
    查到的内容还能「收进我的小本本」，离线时也能再看
"""
import os
import sys
import json
import re
import time
import random
import datetime
import subprocess
import threading
import queue
import traceback
import hashlib
from pathlib import Path
import tempfile
import uuid
import difflib
import webbrowser
import unicodedata
import urllib.parse
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter import font as tkfont

import net_tools
import ui_rounded as UI

CARD_RADIUS = 14
_APP_REF = [None]
_KB_CACHE = {}          # R293：按 (路径, mtime_ns, 大小) 缓存词库解析结果


def notify(title, msg, kind="info"):
    """软件内提示走界面浮层；测试框架会把窗口整体无头化（R224）。"""
    a = _APP_REF[0]
    if a is not None:
        try:
            UI.show_notice(a, title, msg, kind)
            return
        except Exception:
            pass
    if os.environ.get("BRIDGE_QUIET") == "1":
        # R283：自动化 / 验证路径只打印，绝不弹系统框；用户正常使用不受影响。
        print("%s：%s" % (str(title), str(msg)))
        return
    try:
        if kind == "warn":
            messagebox.showwarning(title, msg)
        elif kind == "error":
            messagebox.showerror(title, msg)
        else:
            messagebox.showinfo(title, msg)
    except Exception:
        pass


def theme_by_clock():
    """晚上 19:00–07:00 首次打开默认夜里，别一亮屏就晃眼（R226）。"""
    h = datetime.datetime.now().hour
    return "dark" if (h >= 19 or h < 7) else "light"


APP_NAME = "代沟桥"
APP_SUB = "长辈版 · 看懂年轻人，不用勉强学他们说话"

ABOUT_DESC = ("本机自带 %d 条词条，%s。\n"
              "每条都写了：大白话解释、为什么会这么说、您熟悉的老比方、他们可能怎么说、"
              "您可以怎么接话，以及一句不勉强您的提示。\n"
              "代沟不是谁对谁错，能听懂彼此在说什么，就已经近了一大步。")
ABOUT_SOURCES = ("联网来源：搜狗搜索、头条搜索、维基百科（查词）；百度热搜、哔哩哔哩热门（实时热榜）。"
                 "均为公开页面，不需要账号。")
VERSION = "18.0"

# ---------------------------------------------------------------- 路径
FROZEN = getattr(sys, "frozen", False)
BUNDLE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PKG_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def _fallback_user_dir():
    """包体目录只读时依次退到 APPDATA 与系统临时目录；全失败也给出可用路径。"""
    tmp = tempfile.gettempdir()
    for d in (os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DaigouBridge"),
              os.path.join(tmp, "DaigouBridge")):
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except Exception:
            continue
    return tmp


def _user_dir():
    preferred = os.path.join(PKG_DIR, "我的资料")
    try:
        os.makedirs(preferred, exist_ok=True)
        probe = os.path.join(preferred, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return preferred
    except Exception:
        return _fallback_user_dir()


USER_DIR = _user_dir()
SETTINGS_FILE = os.path.join(USER_DIR, "settings.json")
NOTEBOOK_FILE = os.path.join(USER_DIR, "我的小本本.json")
LOG_FILE = os.path.join(USER_DIR, "运行日志.txt")
NOTEBOOK_TXT = os.path.join(USER_DIR, "我的小本本.txt")


def kb_candidates():
    return [
        os.path.join(PKG_DIR, "本地知识库.json"),       # 包体根目录，用户可直接查看/修改
        os.path.join(BUNDLE_DIR, "data", "knowledge.json"),  # 打包内置的副本
        os.path.join(PKG_DIR, "data", "knowledge.json"),     # 开发时
    ]


def icon_path():
    for p in (os.path.join(PKG_DIR, "assets", "icon.ico"),
              os.path.join(BUNDLE_DIR, "assets", "icon.ico"),
              os.path.join(PKG_DIR, "icon.ico")):
        if os.path.exists(p):
            return p
    return ""


# ---------------------------------------------------------------- 配色 / 字号
# 白天 / 夜里两套配色。控件都在运行时读这些模块级名字，
# 切换时由 apply_theme 替换全局值并重建窗口，整页一起变。
THEMES = {
    "light": {
        "BG": "#F6F1E7", "CARD": "#FFFDF7", "CARD_SOFT": "#F3EADB",
        "HEADER": "#B45F2D", "HEADER_DARK": "#8E4921", "INK": "#332C24",
        "SUB": "#6E6458", "LINE": "#E4D9C6", "ACCENT": "#C0662F", "BTN_INK": "#FFFFFF",
        "ACCENT_DARK": "#A2501F", "GREEN": "#2F7049", "GREEN_BG": "#E4F0E6",
        "GRAY": "#8A8177", "RED": "#B2493F", "WHITE": "#FFFFFF",
        "SUBTLE": "#F7E3D2", "BTN_HOVER": "#F3E4D6", "TOP_BTN_HOVER": "#7A3E1C",
        "SIDE_HOVER": "#E8DBC4", "NAV_ACTIVE": "#E0CDB0", "BLUE": "#4A76A8",
        "BLUE_BORDER": "#B9CFE2", "WARN_BG": "#FBF1DF", "WARN_INK": "#7A5326",
        "GREEN_BORDER": "#C9DFCE", "INPUT_BG": "#FFFFFF",
        "SEL_BG": "#C9DFCE", "SEL_FG": "#332C24",
    },
    "dark": {
        "BG": "#1E1B18", "CARD": "#2A2621", "CARD_SOFT": "#332E27",
        "HEADER": "#4A3527", "HEADER_DARK": "#33241B", "INK": "#F2E9DC",
        "SUB": "#C4B8A7", "LINE": "#6B6052", "ACCENT": "#D98A52", "BTN_INK": "#1E1B18",
        "ACCENT_DARK": "#EBAE78", "GREEN": "#86C9A0", "GREEN_BG": "#26382C",
        "GRAY": "#A79A89", "RED": "#E58B80", "WHITE": "#F7F1E8",
        "SUBTLE": "#DCC7AC", "BTN_HOVER": "#4A3728", "TOP_BTN_HOVER": "#241A13",
        "SIDE_HOVER": "#40382E", "NAV_ACTIVE": "#54473A", "BLUE": "#7FA8D4",
        "BLUE_BORDER": "#3A5570", "WARN_BG": "#33291C", "WARN_INK": "#E8C89A",
        "GREEN_BORDER": "#3A5842", "INPUT_BG": "#221F1B",
        "SEL_BG": "#3A5570", "SEL_FG": "#F2E9DC",
    },
}
VALID_THEMES = tuple(THEMES)


def theme_name(value):
    """脏设置 / 旧版本残留一律回落到白天，不让界面进到未知状态。"""
    return value if value in VALID_THEMES else "light"


def apply_theme(value):
    """把选中的配色写进模块全局；函数体运行时才查名字，重建即全面生效。"""
    name = theme_name(value)
    globals().update(THEMES[name])
    return name


apply_theme("light")   # 导入时就有一套完整配色，任何控件都不会拿到未定义名字


def theme_ttk_style(root):
    """原生 ttk 控件不读配色常量，这里把滚动条一起换成当前主题色（R188）。"""
    try:
        st = ttk.Style(root)
        st.configure("TScrollbar", background=CARD_SOFT, troughcolor=BG,
                     bordercolor=LINE, arrowcolor=INK,
                     darkcolor=BG, lightcolor=CARD_SOFT)
        st.map("TScrollbar", background=[("active", NAV_ACTIVE)])
    except Exception:
        pass

FONT_FAMILY = "Microsoft YaHei"
BASE_SIZES = {"title": 25, "h1": 19, "h2": 16, "body": 15, "small": 12, "btn": 15, "tiny": 11}
STEP = [0, 3, 7]
VALID_LEVELS = {"常见", "进阶", "要紧", "了解就好"}
MAX_ALIASES_PER_ENTRY = 40   # 单个词条最多多少个别名
MAX_ALIAS_LEN = 40           # 单个别名最多多少字
# 同分时优先给出「要紧」（多与钱、隐私、链接有关），再按词长与词名定序
LEVEL_WEIGHT = {"要紧": 3, "常见": 2, "进阶": 1, "了解就好": 0}
FUZZY_CUTOFF = 0.62       # 近似词提示的最低相似度
SUGGEST_CACHE_MAX = 12    # 近似词提示最多缓存多少个未命中查询

# 统一可调参数，避免同一个数字散落在各个函数里
CACHE_TTL = 300          # 热榜缓存秒数
SEARCH_LIMIT = 14        # 单次检索最多返回条数
HIT_LIMIT = 8            # 一句话里最多解释几个新词
MAX_HOT_ITEMS = 30       # 单个热榜来源最多渲染多少条
MAX_QUERY = 60           # 用户输入最大长度
LOG_MAX_BYTES = 200_000  # 运行日志轮转阈值
PAGE_SIZE = 30           # 全部词条每页条数
MAX_SENTENCE = 500       # 一句话翻译允许的最大长度
INDEX_FIELDS = ("term", "plain", "why", "analogy", "example",
                "reply", "attitude", "read")

MAX_NOTEBOOK = 500       # 小本本最多保留条数
MAX_SPEAK_SCAN = 500     # 启动清理朗读草稿最多看多少个文件名
MAX_INFLIGHT = 4         # 同时允许在途的后台任务上限
_INFLIGHT = [0]          # 当前在途任务数（跨页面共享）
_INFLIGHT_LOCK = threading.Lock()
_LOG_LOCK = threading.Lock()

_ERR_POPUP_STATE = [0.0]


def error_popup_due(state, now=None):
    """异常弹窗节流：5 秒内只弹一次，日志照记不误。"""
    now = time.monotonic() if now is None else float(now)
    last = float(state[0])
    if last <= 0 or now - last >= 5:
        state[0] = now
        return True
    return False


DEFAULT_SETTINGS = {
    "online": False,
    "scale": 1,
    "speak": True,
    "wordbank_url": "",
    "theme": "light",
    "theme_auto": True,
}


def clamp_scale(value, default=1):
    """字号档位统一夹到合法下标：脏设置、误调用都不让 F() 抛 IndexError。"""
    try:
        v = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(0, min(len(STEP) - 1, v))


def sanitize_settings(raw):
    """净化可能被手改坏/旧版本残留的 settings.json，保证启动绝不因脏数据崩溃。"""
    d = dict(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return d
    for k in list(d):
        if k not in raw:
            continue
        v = raw[k]
        if k in ("online", "speak"):
            if isinstance(v, (bool, int, float)):
                d[k] = bool(v)
            else:
                d[k] = str(v).strip().lower() in ("1", "true", "yes", "on")
        elif k == "scale":
            d[k] = clamp_scale(v)
        elif k == "wordbank_url":
            d[k] = v if isinstance(v, str) else ""
        elif k == "theme":
            d[k] = theme_name(v)
        elif k == "theme_auto":
            if isinstance(v, bool):
                d[k] = v
            elif isinstance(v, (int, float)):
                d[k] = bool(v)
            elif isinstance(v, str):
                low = v.strip().lower()
                if low in ("1", "true", "yes", "on"):
                    d[k] = True
                elif low in ("0", "false", "no", "off"):
                    d[k] = False
                else:
                    d[k] = True
            else:
                d[k] = True
    return d


def validate_knowledge(d):
    """词库 schema 校验，供设置页与构建期共用；返回 (是否通过, 问题列表)。"""
    issues = []
    if not isinstance(d, dict):
        return False, ["知识库根节点不是对象"]
    entries = d.get("entries")
    if not isinstance(entries, list) or not entries:
        return False, ["缺少词条列表"]
    cats_raw = d.get("categories")
    if not isinstance(cats_raw, list) or not cats_raw or not all(
            isinstance(c, dict) and isinstance(c.get("name"), str)
            and c.get("name").strip() for c in cats_raw):
        issues.append("分类列表不合法")
        cats_raw = []
    cats = {c.get("name") for c in cats_raw if isinstance(c, dict)}
    for c in cats_raw:
        if isinstance(c, dict) and not re.fullmatch(r"#[0-9A-Fa-f]{6}",
                                                    str(c.get("color", ""))):
            issues.append("分类 %s 颜色格式不对" % c.get("name", "?"))
    meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
    if not str(meta.get("version", "")).strip():
        issues.append("缺少知识库版本号")
    term_norm = {}
    for x in entries:
        if isinstance(x, dict):
            term_norm.setdefault(normalize_text(safe_text(x, "term")),
                                 safe_text(x, "term"))
    seen, alias_owner = set(), {}
    for x in entries:
        if not isinstance(x, dict):
            issues.append("存在非对象词条")
            continue
        t = x.get("term", "?")
        tkey = normalize_text(t)
        if tkey in seen:
            issues.append("重复词条: %s" % t)
        seen.add(tkey)
        for k in ("term", "cat", "level", "plain", "why", "analogy",
                  "example", "reply", "attitude"):
            if not isinstance(x.get(k), str) or not x[k].strip():
                issues.append("%s 缺字段 %s" % (t, k))
        al = x.get("aliases")
        if not isinstance(al, list) or not al:
            issues.append("%s 别名不合法" % t)
            al = []
        elif not all(isinstance(a, str) and a.strip() for a in al):
            issues.append("%s 别名含非字符串或空值" % t)
        if len(al) > MAX_ALIASES_PER_ENTRY:
            issues.append("%s 别名条数太多" % t)
        if any(isinstance(a, str) and len(a) > MAX_ALIAS_LEN for a in al):
            issues.append("%s 别名写得太长" % t)
        norm = [normalize_text(a) for a in al if isinstance(a, str)]
        if len(set(norm)) != len(norm):
            issues.append("%s 别名自身重复" % t)
        for a in norm:
            if not a:
                continue
            if a in term_norm and a != tkey:
                issues.append("%s 别名与词条名冲突: %s" % (t, a))
                continue
            if a in alias_owner and alias_owner[a] != t:
                issues.append("别名冲突: %s 同时指向 %s 与 %s" % (a, alias_owner[a], t))
            alias_owner[a] = t
        # 词库可能被手工改坏：cat / level 是字典或列表时，
        # "in set" 会抛 TypeError，校验器自己先倒下，连问题列表都给不出。
        cat = x.get("cat")
        if not isinstance(cat, str) or cat not in cats:
            issues.append("%s 分类未登记" % t)
        lvl = x.get("level")
        if not isinstance(lvl, str) or lvl not in VALID_LEVELS:
            issues.append("%s 等级不合法" % t)
        for k in ("read", "source", "saved_at"):
            if k in x and not isinstance(x[k], str):
                issues.append("%s 的%s不是一段文字" % (t, k))
    return (not issues), issues

FRIENDLY_HINTS = (
    ("缺字段", "有词条少写了一小段说明，不影响别的词条照常看。"),
    ("别名", "有些说法归到了不同的词上，查的时候可能要多试一个写法。"),
    ("分类", "有几条词的归类看着不太对，翻分类时可能找不到。"),
    ("重复", "有词条收重了，翻看时可能见到两张一样的卡片。"),
    ("版本", "这份词库没写清是哪一版，不影响照常查词。"),
    ("颜色", "有几个分类的配色写得不太规范，不影响内容。"),
)


def friendly_issue(text):
    """把给维护者看的校验问题，换成长辈能看懂、又不吓人的说法。"""
    s = str(text or "")
    for key, hint in FRIENDLY_HINTS:
        if key in s:
            return hint
    return "词库里有几处小地方要留意，不影响您照常查词。"


def kb_health(d):
    """给用户看的词库健康摘要；词库可能被改坏，一律按最坏情况取值。"""
    ok, issues = validate_knowledge(d)
    d = d if isinstance(d, dict) else {}
    e = d.get("entries")
    e = e if isinstance(e, list) else []
    cats = d.get("categories")
    cats = ([c for c in cats
             if (isinstance(c, dict) and isinstance(c.get("name"), str)
                 and c["name"].strip())
             or (isinstance(c, str) and c.strip())]
            if isinstance(cats, list) else [])
    meta = d.get("meta")
    meta = meta if isinstance(meta, dict) else {}
    aliases = sum(1 for x in e if isinstance(x, dict)
                  for a in (x.get("aliases") if isinstance(x.get("aliases"), list) else [])
                  if isinstance(a, str) and a.strip())
    friendly = [friendly_issue(i) for i in issues[:3]]
    rest = max(0, len(issues) - 3)
    if rest:
        friendly.append("另外还有 %d 处小地方，不影响您照常查词。" % rest)
    return {"ok": ok, "entries": len(e),
            "categories": len(cats),
            "aliases": aliases,
            "version": str(meta.get("version", "") or ""),
            "issues": issues[:3],
            "friendly": friendly}


def darken(hex_color, factor=0.80):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % (int(r * factor), int(g * factor), int(b * factor))


def normalized_spans(text):
    """逐字符归一化，返回 (扁平文本, 每个字符在原串中的下标)。

    与 normalize_text 共用同一套规则，保证「检索」和「定位」不会各算各的；
    保留位置映射后，就能把归一化命中精确地还原成原句里的真实写法。"""
    flat, pos = [], []
    # 先做 NFC 把「字母 + 组合重音符」合成一个字符，再做 NFKC；
    # 位置映射基于合成后的文本，find_in_text 的原文也要用同一口径。
    text = unicodedata.normalize("NFC", str(text or ""))
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch).lower():
            if c.isspace() or c == "\u3000":
                continue
            if not (c.isalnum() or "\u4e00" <= c <= "\u9fff" or c == "_"):
                continue
            flat.append(c)
            pos.append(i)
    return "".join(flat), pos


_NORM_CACHE = {}


def norm_cached(s):
    """R310：按原文缓存归一化结果，索引重建时直接查表。"""
    v = _NORM_CACHE.get(s)
    if v is None:
        v = normalize_text(s)
        if len(_NORM_CACHE) >= 4000:
            _NORM_CACHE.pop(next(iter(_NORM_CACHE)))  # R330：逐项淘汰
        _NORM_CACHE[s] = v
    return v


def normalize_text(text):
    """检索归一化：全角转半角、统一小写、去掉空白与标点。"""
    return normalized_spans(text)[0]

def sanitize_query(text, limit=MAX_QUERY):
    """清洗用户输入：与联网模块 clean_term 共用同一套净化口径，
    额外清掉方向符与零宽字符；界面展示保留原来的大小写。"""
    return net_tools.clean_term(text, limit, lower=False)


FRIENDLY_NET_HINTS = (
    ("证书", "这个网站的安全证书没通过核对，换一条来源再试试。"),
    ("timed out", "网上那边回得慢，过一会儿再试；本机内容照样能看。"),
    ("timeout", "网上那边回得慢，过一会儿再试；本机内容照样能看。"),
    ("超时", "网上那边回得慢，过一会儿再试；本机内容照样能看。"),
    ("上限", "网上这份内容太长了，先不看了；本机内容照样能看。"),
    ("没开联网", "现在是离线模式，没有去网上取内容。"),
    ("网址", "这个网址不太对，本机词库不受影响。"),
    ("格式", "网上这份内容的格式不太对，先跳过；本机内容照样能看。"),
)


def friendly_net_error(text):
    """把技术异常翻成长辈看得懂、又不吓人的一句话。"""
    s = tidy(str(text or ""), 160)
    low = s.lower()
    for key, hint in FRIENDLY_NET_HINTS:
        if key.lower() in low:
            return hint
    return ("网上暂时没取到，本机的内容照样能看；过一会儿再试就好。" if s
            else "网上暂时没取到，本机的内容照样能看。")


def network_result(r):
    """统一 async_run 的返回值：字典按 ok 判定，二元组按第一位判定。"""
    if isinstance(r, dict):
        if r.get("ok"):
            msg = tidy(safe_text(r, "msg") or safe_text(r, "summary"), 80)
            return True, msg or "检测完成"
        return False, "检测没成功：" + (tidy(safe_text(r, "error"), 60) or "请再试一次")
    if isinstance(r, (tuple, list)) and len(r) == 2:
        # 第二项可能是字典 / 数字，直接 str() 会把 Python 字面量显示给长辈。
        msg = tidy(r[1], 80) if isinstance(r[1], str) else ""
        return bool(r[0]), (msg or ("检测完成" if r[0] else "检测没成功，请再试一次"))
    return False, "检测结果没看懂，请再试一次"


def sanitize_sentence(text, limit=MAX_SENTENCE):
    """给「这句话啥意思」用的清洗：保留换行与标点、去控制符、上限更宽。

    查词输入框限 60 字是合理的，但孩子发来的一段话往往上百字，
    直接复用 sanitize_query 会把后半段悄悄丢掉。"""
    s = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", str(text or "")))
    s = net_tools.INVISIBLE_RE.sub("", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")  # Windows 复制常见 CRLF
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", s)
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()[:limit]


def clean_stale_speak_files(folder=None, max_age_hours=24):
    """只清自己生成的、超过一天的朗读明文草稿；不动任何用户文件。"""
    import time as _time
    folder = folder or USER_DIR
    removed = 0
    try:
        now = _time.time()
        for name in sorted(os.listdir(folder)):
            if not (name.startswith("朗读内容_") and name.endswith(".txt")):
                continue
            p = os.path.join(folder, name)
            try:
                if os.path.isfile(p) and now - os.path.getmtime(p) > max_age_hours * 3600:
                    os.remove(p)
                    removed += 1
            except Exception:
                pass
    except Exception:
        pass
    return removed


def speak_tmp_path():
    """每次朗读用独立文件名：连点两次不会互相覆盖，也不会留下脏文件。"""
    return os.path.join(USER_DIR, "朗读内容_%s.txt" % uuid.uuid4().hex)


def safe_url(url):
    """只放行规范化后的 http/https 网址；与联网模块共用同一份白名单。"""
    return net_tools.safe_http_url(url)


def tidy(text, limit=320):
    """清掉网上摘录里的表情符号与多余空白，控制长度。
    网上字段可能是数字或字典，先统一成字符串再清洗。"""
    if text is None:
        return ""
    text = str(text)
    # 网页里夹带的方向符 / 零宽字符会把显示顺序弄反，控制符会撑破控件。
    text = net_tools.INVISIBLE_RE.sub("", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    if not text:
        return ""
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    # 去掉常见网页残留
    text = re.sub(r"(AI生成|仅供参考|查看更多|QQ浏览器内打开|分享至|调用CodeBuddy生成)", "", text)
    text = re.sub(r"\s+", " ", text).strip(" 　·-—…|")
    if len(text) > limit:
        cut = text[:limit]
        p = max(cut.rfind("。"), cut.rfind("！"), cut.rfind("？"), cut.rfind("；"))
        text = cut[:p + 1] if p > limit * 0.5 else cut[:limit] + "…"
    return text


def safe_text(entry, key, default=""):
    """词条字段可能是 None / 数字 / 缺失（尤其网上取来的），统一安全取字符串。"""
    if not isinstance(entry, dict):
        return default
    v = entry.get(key, default)
    if v is None:
        return default
    return v if isinstance(v, str) else str(v)


def search_heading(shown, total):
    """命中被上限截断时明说，不把「只显示了 14 条」说成「找到 14 条」。"""
    if total > shown:
        return "相关的不少，先给您看最贴近的 %d 条（共 %d 条）" % (shown, total)
    return "本机知识库里找到 %d 条" % shown


def clamp_page(page, total, page_size=PAGE_SIZE):
    """把页码夹到合法范围：负数、超大、非数字、空词库都不会让分页越界。"""
    def to_int(v, default):
        try:
            return int(v)
        except (TypeError, ValueError):
            return default
        except OverflowError:
            # R335：正负无穷按超大 / 超小值处理，别回落成第 0 页。
            return 10 ** 9 if float(v) > 0 else -1

    page = to_int(page, 0)
    size = max(1, to_int(page_size, PAGE_SIZE))
    total = max(0, to_int(total, 0))
    pages = max(1, (total + size - 1) // size)
    return max(0, min(page, pages - 1))


def dir_uri(path):
    """把本地目录转成标准 file:// 地址，正确转义中文、空格与盘符。"""
    if not isinstance(path, str) or not path.strip():
        return ""                      # R267：空路径不该被解析成当前目录
    if not os.path.isabs(path):
        return ""                      # R289：相对路径也不该解析成工程目录
    try:
        return Path(os.path.abspath(path)).as_uri()
    except Exception:
        # 回落分支也要转义中文、空格与 #，否则地址会被浏览器截断。
        return "file:///" + urllib.parse.quote(str(path).replace("\\", "/"))


def safe_list(value):
    """网上取来的分组/条目可能是 None 或非列表：统一成「只含字典」的列表。"""
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def safe_str_list(value):
    """网上取来的句子列表可能混入 None/数字：统一成只含字符串的列表。"""
    return [x for x in value if isinstance(x, str)] if isinstance(value, list) else []


def first_clause(text, limit=20):
    """把一句话缩成适合联网搜索的关键词：取第一个标点前的小句，
    按空白累积完整词，不把英文词/数字串从中间切断。"""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return ""
    head = re.split(r"[，。！？；、,.!?;\n]", s, 1)[0].strip() or s
    if len(head) <= limit:
        return head
    words, picked = head.split(" "), []
    for w in words:
        cand = " ".join(picked + [w])
        if len(cand) > limit and picked:
            break                      # 再加就超了，且前面已有完整词
        picked.append(w)
        if len(cand) >= limit:
            break
    out = " ".join(picked).strip()
    # 单个超长词无边界可退，取前缀即可（联网搜索仍能命中）。
    return out[:limit] if out else head[:limit]


def replace_terms(text, hits):
    """一次性把命中词换成括注：脏命中项跳过，大小写映射一次建表。"""
    if not text or not hits:
        return text
    info = {}
    for k, e in hits:
        if not k or not isinstance(e, dict):
            continue
        plain = tidy(safe_text(e, "plain"), 22)
        if plain:
            info.setdefault(str(k).lower(), plain)
    if not info:
        return text
    keys = sorted(info, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(k) for k in keys), re.I)

    def once_match(m):
        hit = info.get(m.group(0).lower())
        return "（%s）" % hit if hit else m.group(0)

    return pattern.sub(once_match, text)


def sanitize_notebook(raw, limit=MAX_NOTEBOOK):
    """启动时净化小本本：丢掉非字典/空词、统一归一化去重、限制字段长度。"""
    out, seen = [], set()
    if not isinstance(raw, list):
        return out
    try:
        limit = int(limit)
    except (TypeError, ValueError, OverflowError):
        limit = MAX_NOTEBOOK
    if limit <= 0:
        return out
    for e in raw:
        if not isinstance(e, dict):
            continue
        term = sanitize_query(safe_text(e, "term"), 40).strip()
        key = normalize_text(term)
        if not key or key in seen:
            continue
        seen.add(key)
        clean = {"term": term}
        for k in ("cat", "level", "plain", "why", "analogy", "example",
                  "reply", "attitude", "source", "saved_at", "read"):
            v = safe_text(e, k)
            if v:
                clean[k] = sanitize_query(v, 600)
        al = e.get("aliases")
        # 与 add_to_notebook 用同一套净化口径；此处曾误写未定义的 clean_term，
        # 导致小本本里存了带别名的词条后重启就崩溃（在线词库更新会带别名）。
        clean["aliases"] = ([sanitize_query(str(a), 40) for a in al
                             if isinstance(a, (str, int, float))][:12]
                            if isinstance(al, list) else [])
        out.append(clean)
        if len(out) >= limit:
            break
    return out


def pick_daily(entries, date_key=None, salt=""):
    """按日期确定性地挑一条：同一天打开软件看到的都是同一条。

    用 md5(日期+盐) 做种子，不依赖 random，也不写额外状态文件；
    这样「今天先看一条」才真的名副其实。"""
    if not isinstance(entries, (list, tuple)) or not entries:
        return {}
    key = (date_key or datetime.date.today().isoformat()) + str(salt)
    seed = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:8], 16)
    return entries[seed % len(entries)]


def retry_replace(tmp, path):
    """把临时文件替换到目标：只在 Windows 并发「拒绝访问」时退避重试。

    目录不存在、磁盘只读这类错误立刻失败，不做 8 次无意义的等待；
    save_json 与 atomic_write 共用这一份实现，行为不再各写各的。"""
    import errno as _errno
    retryable = (_errno.EACCES, _errno.EPERM, _errno.EAGAIN)
    for attempt in range(8):
        try:
            os.replace(tmp, path)
            return True
        except OSError as e:
            if not isinstance(e, PermissionError) and e.errno not in retryable:
                raise
            if attempt == 7:
                raise
            time.sleep(0.005 * (attempt + 1))
    return False


def atomic_write(path, text):
    """纯文本也走原子写入：同目录唯一临时文件 + 刷盘 + os.replace。"""
    tmp = ""
    try:
        folder = os.path.dirname(os.path.abspath(path))
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder,
                                        prefix=".bridge_", suffix=".tmp",
                                        delete=False) as f:
            tmp = f.name
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        return retry_replace(tmp, path)
    except Exception:
        try:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, data):
    """原子写入：同目录「唯一」临时文件 + 刷盘 + os.replace。

    固定 .tmp 会让并发写互相覆盖；唯一临时文件让两个线程/进程各写各的，
    目标文件永远只会是某一版的完整 JSON。"""
    tmp = ""
    try:
        folder = os.path.dirname(os.path.abspath(path))
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder,
                                        prefix=".bridge_", suffix=".tmp",
                                        delete=False) as f:
            tmp = f.name
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        # Windows 上两个线程同时 replace 同一目标时，会短暂抛出 WinError 5
        # 「拒绝访问」；目标文件本身没有损坏，重试几次即可，不能让写失败
        # 变成「收藏没保存」。仅对可重试的 OSError 重试，其余异常照常上报。
        return retry_replace(tmp, path)
    except Exception:
        try:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False

# ================================================================ 主程序
class App:
    def __init__(self, root):
        self.root = root
        _APP_REF[0] = self
        _raw = load_json(SETTINGS_FILE, {})
        if not isinstance(_raw, dict):
            _raw = {}
        if _raw.get("theme_auto", True) or not _raw.get("theme"):
            _raw["theme"] = theme_by_clock()
            _raw["theme_auto"] = True
        self.settings = sanitize_settings(_raw)
        net_tools.set_network_enabled(bool(self.settings["online"]))
        apply_theme(self.settings.get("theme"))
        self.scale = self.settings["scale"]

        self.kb_path = ""
        self.kb = {"meta": {}, "categories": [], "entries": []}
        self._load_kb()
        self.notebook = sanitize_notebook(load_json(NOTEBOOK_FILE, []))
        self.all_entries = self.kb["entries"] + [
            dict(e, cat="我的小本本") for e in self.notebook]
        self._build_index()
        self.cat_colors = {c["name"]: c.get("color", ACCENT)
                           for c in self.kb.get("categories", [])}
        self.cat_names = [c["name"] for c in self.kb.get("categories", [])]

        self._fonts = {}
        self.current = None
        self.active_canvas = None
        self.req_token = 0
        self.nav_items = []
        self.hot_cache = None
        self.hot_token = 0
        self.daily = None

        self._build_window()
        self._build_chrome()
        self.root.bind_all("<MouseWheel>", self._on_wheel)
        clean_stale_speak_files()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._ui_queue = queue.Queue()
        self._pump_id = None        # 没有后台任务时不留任何 pending after 回调
        self.show(self.page_home)

    # ------------------------------------------------------------ 数据
    def _load_kb(self):
        """逐个尝试词库副本；任一损坏自动换下一个，不弹窗打断长辈使用。"""
        self.kb_problem = ""
        self.kb_source_note = ""
        self.kb = {"meta": {}, "categories": [], "entries": []}
        self.kb_path = ""
        _cands = kb_candidates()
        for p in _cands:
            if not os.path.exists(p):
                continue
            try:
                st = os.stat(p)
                key = (p, st.st_mtime_ns, st.st_size)
                d = _KB_CACHE.get(key)
                if d is None:
                    with open(p, "r", encoding="utf-8") as f:
                        d = json.load(f)
                    ok, issues = validate_knowledge(d)
                    if not ok:
                        raise ValueError("；".join(issues[:2]))
                    if len(_KB_CACHE) >= 4:
                        _KB_CACHE.pop(next(iter(_KB_CACHE)))  # R331
                    _KB_CACHE[key] = d
                self.kb, self.kb_path, self.kb_problem = d, p, ""
                # 与「误导性警告」区分：不吓人，但也不装作什么都没发生。
                # 用户自己那份主词库被跳过时，明说现在用的是内置备用副本。
                if p != kb_candidates()[0]:
                    self.kb_source_note = ("现在用的是软件内置的备用词库；"
                                           "您自己那份「本地知识库.json」可能有点问题，"
                                           "重新拷一份就好。")
                return
            except Exception:
                self.kb_problem = "某个词库文件读不出来，已自动换用备用副本"
                continue
        if not self.kb_path:
            self.kb_problem = "没找到可用的本地知识库，软件仍可使用，但内容为空"

    def save_settings(self):
        self.settings["scale"] = self.scale
        ok = save_json(SETTINGS_FILE, self.settings)
        if not ok:
            try:
                self.status_right.configure(text="设置没能存到本机，请检查文件夹是否只读")
            except Exception:
                pass
        return ok

    def add_to_notebook(self, entry, batch=None):
        """收藏：归一化去重、丢弃空词与非字典条目，保证小本本始终可解析。"""
        # 先清掉上一次的写失败文案：否则「已收过 / 空词」这类早退会把
        # 过期的「没能存到本机」继续带给用户。
        self.notebook_error = ""
        if not isinstance(entry, dict):
            return False
        term = sanitize_query(safe_text(entry, "term"), 40).strip()
        if not term:
            return False
        key = normalize_text(term)
        # 本机词库里已经有这个词了，就不必再收一份，
        # 免得「全部词条」里出现同名两条，长辈翻起来以为重复。
        if any(normalize_text(safe_text(e, "term")) == key
               for e in self.kb.get("entries", []) if isinstance(e, dict)):
            return False
        if any(normalize_text(safe_text(e, "term")) == key for e in self.notebook):
            return False
        keep = {k: safe_text(entry, k) for k in
                ("cat", "level", "plain", "why", "analogy", "example",
                 "reply", "attitude", "read")}
        keep["term"] = term
        # 与启动净化（sanitize_notebook）同一口径：最多 12 条、每条 40 字。
        keep["aliases"] = [
            sanitize_query(str(a), 40) for a in
            (entry.get("aliases") if isinstance(entry.get("aliases"), list) else [])
            if isinstance(a, str) and str(a).strip()][:12]
        keep["source"] = safe_text(entry, "source")
        keep["saved_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        before = list(self.notebook)
        self.notebook.append(keep)
        # 写入时就守住上限，只留最近收的：旧版只在启动时截断，
        # 长辈连着收会「看着收进去了、重启却少了最早之外的新条目」。
        if len(self.notebook) > MAX_NOTEBOOK:
            self.notebook = self.notebook[-MAX_NOTEBOOK:]
        if isinstance(batch, list):
            batch.append(keep)          # 批量模式：先攒着，最后一次写盘
            return True
        if not save_json(NOTEBOOK_FILE, self.notebook):
            self.notebook = before
            self.notebook_error = "小本本没能存到本机，请检查「我的资料」文件夹是否只读。"
            return False
        self.notebook_error = ""
        self._refresh_notebook_view()
        return True

    def _refresh_notebook_view(self):
        self.all_entries = self.kb["entries"] + [
            dict(e, cat="我的小本本") for e in self.notebook]
        self._build_index()

    def add_to_notebook_batch(self, entries):
        """批量收藏：一次去重、一次写盘、一次重建索引；写失败整体回滚。"""
        if not isinstance(entries, (list, tuple)):
            return 0
        before = list(self.notebook)
        batch = []
        for e in entries:
            self.add_to_notebook(e, batch=batch)
        if not batch:
            return 0
        if not save_json(NOTEBOOK_FILE, self.notebook):
            self.notebook = before
            self.notebook_error = "小本本没能存到本机，请检查「我的资料」文件夹是否只读。"
            self._refresh_notebook_view()
            return 0
        self.notebook_error = ""
        self._refresh_notebook_view()
        return max(0, len(self.notebook) - len(before))

    def export_notebook(self):
        """把小本本导出成记事本就能看的纯文本，方便打印或发给家人。"""
        lines = ["代沟桥 · 我的小本本",
                 "导出时间：%s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "共 %d 条" % len(self.notebook), ""]
        if not self.notebook:
            lines.append("（还没有收过词条。在词条详情里点「收进我的小本本」即可。）")
        for i, e in enumerate(self.notebook, 1):
            lines.append("%d. %s" % (i, safe_text(e, "term")))
            lines.append("   大白话：" + safe_text(e, "plain"))
            for label, key in (("为什么这么说", "why"), ("他们可能这样说", "example"),
                               ("打个比方", "analogy"), ("可以这样接话", "reply"),
                               ("多说一句", "attitude")):
                v = safe_text(e, key)
                if v:
                    lines.append("   %s：%s" % (label, v))
            lines.append("")
        try:
            if not atomic_write(NOTEBOOK_TXT, "\n".join(str(x) for x in lines)):
                return ""
            return NOTEBOOK_TXT
        except Exception:
            self._log(traceback.format_exc())
            return ""

    def in_notebook(self, term):
        """与 add_to_notebook 使用同一套归一化口径，避免全角/空格写法重复收藏。"""
        key = normalize_text(safe_text({"term": term}, "term"))
        if not key:
            return False
        return any(normalize_text(safe_text(e, "term")) == key
                   for e in self.notebook if isinstance(e, dict))

    def in_local_kb(self, term):
        """本机词库已有这个词：详情页不该再摆一个点了必然被拒的收藏按钮。"""
        key = normalize_text(term)
        if not key:
            return False
        return any(normalize_text(safe_text(e, "term")) == key
                   for e in self.kb.get("entries", []) if isinstance(e, dict))

    def _collect_from_detail(self, e, back):
        """详情页收藏：写盘失败要明说，不能悄悄刷新一下就当作收好了。"""
        if not self.add_to_notebook(e) and getattr(self, "notebook_error", ""):
            messagebox.showwarning("没能收好", self.notebook_error)
        self.show(self.page_detail, e, back)

    # ------------------------------------------------------------ 字体
    def F(self, key):
        k = (key, self.scale)
        if k not in self._fonts:
            size = BASE_SIZES.get(key, 15) + STEP[min(self.scale, len(STEP) - 1)]
            weight = "bold" if key in ("title", "h1", "h2", "btn") else "normal"
            self._fonts[k] = tkfont.Font(family=FONT_FAMILY, size=size, weight=weight)
        return self._fonts[k]

    # ------------------------------------------------------------ 窗口骨架
    def _build_window(self):
        self.root.title(APP_NAME + " · " + APP_SUB)
        self.root.geometry("1200x820")
        self.root.minsize(980, 680)
        self.root.configure(bg=BG)
        theme_ttk_style(self.root)
        ip = icon_path()
        if ip:
            try:
                self.root.iconbitmap(ip)
            except Exception:
                pass

    def _build_chrome(self):
        top = tk.Frame(self.root, bg=HEADER, height=96)
        top.pack(side="top", fill="x")
        top.pack_propagate(False)

        left = tk.Frame(top, bg=HEADER)
        left.pack(side="left", padx=26, pady=12)
        tk.Label(left, text=APP_NAME, bg=HEADER, fg=WHITE,
                 font=self.F("title")).pack(anchor="w")
        tk.Label(left, text=APP_SUB, bg=HEADER, fg=SUBTLE,
                 font=self.F("small")).pack(anchor="w", pady=(2, 0))

        right = tk.Frame(top, bg=HEADER)
        right.pack(side="right", padx=22, pady=20)
        self.theme_btn = UI.RoundButton(
            right, text=("白天" if self.settings.get("theme") == "dark"
                         else "夜里"),
            command=self._toggle_theme, bg=HEADER_DARK, fg=WHITE,
            font=self.F("small"), padx=14, pady=7, radius=12)
        self.theme_btn.pack(side="left", padx=(0, 10))
        self.net_label = tk.Label(right, text="", bg=HEADER_DARK, fg=WHITE,
                                  font=self.F("small"), padx=14, pady=8)
        self.net_label.pack(side="left", padx=(0, 10))
        self.net_btn = tk.Button(right, text="", command=self.toggle_online,
                                 bg=INPUT_BG, fg=ACCENT_DARK, font=self.F("btn"),
                                 relief="flat", padx=16, pady=7, cursor="hand2",
                                 activebackground=BTN_HOVER)
        self.net_btn.pack(side="left", padx=(0, 10))
        tk.Button(right, text="设置", command=lambda: self.show(self.page_settings),
                  bg=HEADER_DARK, fg=WHITE, font=self.F("btn"), relief="flat",
                  padx=16, pady=7, cursor="hand2",
                  activebackground=TOP_BTN_HOVER).pack(side="left")

        body = tk.Frame(self.root, bg=BG)
        body.pack(side="top", fill="both", expand=True)

        side = tk.Frame(body, bg=CARD_SOFT, width=248)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.side = side

        tk.Label(side, text=" 常 用 ", bg=CARD_SOFT, fg=SUB,
                 font=self.F("small")).pack(anchor="w", padx=16, pady=(22, 8))
        nav = [
            ("首页", self.page_home, ()),
            ("查一查", self.page_search, ("", False)),
            ("这句话啥意思", self.page_translate, ()),
            ("年轻人在聊啥", self.page_hot, ()),
            ("全部词条", self.page_all, ()),
            ("设置", self.page_settings, ()),
        ]
        for text, cmd, args in nav:
            b = tk.Button(side, text=text, command=lambda f=cmd, a=args: self.show(f, *a),
                          bg=CARD_SOFT, fg=INK,
                          font=self.F("btn"), relief="flat", anchor="w",
                          padx=14, pady=12, cursor="hand2",
                          activebackground=SIDE_HOVER, bd=0)
            b.pack(fill="x", padx=10, pady=2)
            self.nav_items.append((cmd, b))

        tip = tk.Frame(side, bg=CARD_SOFT)
        tip.pack(side="bottom", fill="x", pady=18, padx=16)
        tk.Label(tip, text="内容都在本机\n不用网也能看", bg=CARD_SOFT, fg=SUB,
                 font=self.F("small"), justify="left").pack(anchor="w")
        self.side_count = tk.Label(tip, text="", bg=CARD_SOFT, fg=ACCENT_DARK,
                                   font=self.F("small"), justify="left")
        self.side_count.pack(anchor="w", pady=(8, 0))

        self.content = tk.Frame(body, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        bar = tk.Frame(self.root, bg=CARD_SOFT, height=34)
        bar.pack(side="bottom", fill="x")
        bar.pack_propagate(False)
        self.status_left = tk.Label(bar, text="", bg=CARD_SOFT, fg=SUB,
                                    font=self.F("tiny"))
        self.status_left.pack(side="left", padx=16)
        self.status_right = tk.Label(bar, text="", bg=CARD_SOFT, fg=SUB,
                                     font=self.F("tiny"))
        self.status_right.pack(side="right", padx=16)

        # 记下顶栏/侧栏/状态栏里每个控件的字号档位，
        # 字号切换时才能连这些「已经建好」的控件一起放大。
        font_key = {self.F(k).name: k for k in BASE_SIZES}
        self._chrome_font_widgets = []

        def collect(w):
            for c in w.winfo_children():
                try:
                    k = font_key.get(c.cget("font"))
                    if k:
                        self._chrome_font_widgets.append((c, k))
                except Exception:
                    pass
                collect(c)

        collect(self.root)
        self._refresh_chrome()

    def _refresh_chrome_fonts(self):
        """字号切换后，把顶栏/侧栏/状态栏已建好的控件一并换成新字体。"""
        for w, key in getattr(self, "_chrome_font_widgets", []):
            try:
                if w.winfo_exists():
                    w.configure(font=self.F(key))
            except Exception:
                pass

    def _refresh_chrome(self):
        online = bool(self.settings.get("online"))
        self.net_label.configure(
            text=("● 已联网 · 可查实时信息" if online else "○ 离线模式 · 只用本机内容"),
            bg=(GREEN if online else HEADER_DARK))
        self.net_btn.configure(text=("联网：开（点此关闭）" if online else "联网：关（点此打开）"))
        self.side_count.configure(text="本机词条 %d 条\n小本本 %d 条" %
                                       (len(self.kb["entries"]), len(self.notebook)))
        left_text = "%s  |  %s" % (APP_NAME + " " + VERSION,
                                   "知识库：" + (os.path.basename(self.kb_path) or "无"))
        if getattr(self, "kb_problem", ""):
            left_text += "  |  " + self.kb_problem
        if getattr(self, "kb_source_note", ""):
            left_text += "  |  " + self.kb_source_note
        if getattr(self, "settings_error", ""):
            left_text += "  |  " + self.settings_error
        self.status_left.configure(text=left_text)
        self.status_right.configure(
            text=("联网已开启" if online else "离线运行 · 不发出网络请求") +
                 "  |  " + datetime.datetime.now().strftime("%H:%M"))
        for cmd, b in self.nav_items:
            active = self.current is not None and self.current[0] == cmd
            b.configure(bg=(NAV_ACTIVE if active else CARD_SOFT),
                        fg=(ACCENT_DARK if active else INK))

    def toggle_online(self):
        self._set_online(not bool(self.settings.get("online")))
        if self.settings["online"]:
            messagebox.showinfo(
                "联网已打开",
                "现在可以：\n\n"
                "· 查本机词库里还没有的新词（去看实时网页）\n"
                "· 看此刻的热搜和热门视频\n\n"
                "网上内容会标明来源和时间，仅供参考。\n"
                "随时点右上角按钮就能关掉，关掉后软件完全离线。")
        else:
            messagebox.showinfo("已回到离线", "现在只用本机知识库，不会发出任何网络请求。")
        if self.current:
            # current 存的是 (页面函数, 参数元组)，要展开参数再重放；
            # 否则带参页面（查一查、全部词条）会把整个元组当成一个参数传进去。
            self.show(self.current[0], *self.current[1])

    # ------------------------------------------------------------ 通用控件
    def show(self, func, *args):
        # 配色是模块级全局；每次渲染前先同步本实例设置里的主题，
        # 免得多窗口 / 自检夹具之间互相串味（R186）。
        apply_theme(self.settings.get("theme"))
        self.req_token += 1
        self.current = (func, args)
        for w in self.content.winfo_children():
            w.destroy()
        self.active_canvas = None
        try:
            func(*args)
        except Exception:
            self._log(traceback.format_exc())
            tk.Label(self.content, text="这一页出了点小问题，可以点左侧其它栏目再回来。",
                     bg=BG, fg=RED, font=self.F("body")).pack(pady=40)
        self._refresh_chrome()

    def scroll(self):
        outer = tk.Frame(self.content, bg=BG)
        outer.pack(fill="both", expand=True)
        cv = tk.Canvas(outer, bg=BG, highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(outer, orient="vertical", command=cv.yview)
        inner = tk.Frame(cv, bg=BG)
        win = cv.create_window((0, 0), window=inner, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfig(win, width=e.width))
        self.active_canvas = cv
        return inner

    def _on_wheel(self, event):
        if self.active_canvas is None:
            return
        if isinstance(event.widget, (tk.Text, tk.Entry)):
            return
        try:
            self.active_canvas.yview_scroll(int(-event.delta / 120) * 2, "units")
        except Exception:
            pass

    def L(self, parent, text, key="body", fg=None, bg=None, **kw):
        """统一标签；宽度随容器变化自动换行，调大字号也不裁字。

        同一个父容器只挂一个 <Configure> 绑定，其余标签登记在容器上批量更新，
        避免一页上百个标签就挂上百个回调。"""
        # 默认色在运行时取：写进默认参数会在函数定义时绑死白天配色。
        fg = INK if fg is None else fg
        bg = BG if bg is None else bg
        wrap = kw.pop("wrap", 860)
        lab = tk.Label(parent, text=text, font=self.F(key), fg=fg, bg=bg,
                       wraplength=wrap, justify="left", anchor="nw", **kw)
        if wrap:
            bucket = getattr(parent, "_bridge_labels", None)
            if bucket is None:
                bucket = []
                parent._bridge_labels = bucket

                def fit(event, p=parent):
                    width = max(260, event.width - 40)
                    for target, base in getattr(p, "_bridge_labels", ()):
                        try:
                            target.configure(wraplength=min(base, width))
                        except Exception:
                            pass
                parent.bind("<Configure>", fit, add="+")
            bucket.append((lab, wrap))
        return lab

    def B(self, parent, text, cmd, bg=None, fg=None, key="btn", padx=18, pady=9):
        bg = ACCENT if bg is None else bg
        fg = BTN_INK if fg is None else fg
        # R223：自绘圆角按钮；cget/configure/winfo_class 对上层保持兼容。
        return UI.RoundButton(parent, text=text, command=cmd, bg=bg, fg=fg,
                              font=self.F(key), padx=padx, pady=pady,
                              activebackground=darken(bg, 0.85),
                              activeforeground=fg, relief="flat", bd=0,
                              cursor="hand2")

    def card(self, parent, bg=None, padx=20, pady=16):
        bg = CARD if bg is None else bg
        # R222：圆角由 Canvas 自绘；返回的仍是普通 Frame，页面代码不用改。
        return UI.RoundedCard(parent, bg, LINE, BG, radius=CARD_RADIUS,
                              padx=padx, pady=pady).inner

    def section(self, parent, text, color=None):
        color = ACCENT if color is None else color
        f = tk.Frame(parent, bg=BG)
        f.pack(fill="x", padx=24, pady=(20, 4))
        mark = tk.Canvas(f, bg=BG, width=8, height=22,
                         highlightthickness=0, bd=0)
        UI.round_rect(mark, 0, 0, 8, 22, 4, fill=color, outline=color)
        mark.pack(side="left", padx=(0, 10))
        tk.Label(f, text=text, bg=BG, fg=INK, font=self.F("h2")).pack(side="left")
        return f

    def _log(self, msg):
        """写运行日志；超过 LOG_MAX_BYTES 自动保留尾部，避免长期运行撑大包体。
        多个后台线程都会写日志，轮转时 open(w) 会截断文件，整段必须互斥。"""
        with _LOG_LOCK:
            try:
                if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX_BYTES:
                    keep = LOG_MAX_BYTES // 2
                    with open(LOG_FILE, "rb") as f:
                        f.seek(-keep, os.SEEK_END)
                        tail = f.read().decode("utf-8", "ignore")
                    with open(LOG_FILE, "w", encoding="utf-8") as f:
                        f.write("（前面的日志已自动清理）\n" + tail)
                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write("\n[%s] %s\n" % (datetime.datetime.now(), msg))
            except Exception:
                pass

    # ------------------------------------------------------------ 异步
    def _cancel_pump(self):
        """关窗前撤掉还没触发的泵回调，避免窗口没了 Tcl 还报找不到命令。"""
        pid = getattr(self, "_pump_id", None)
        if pid:
            try:
                self.root.after_cancel(pid)
            except Exception:
                pass
        self._pump_id = None

    def _pump(self):
        """只在主线程碰 Tk：worker 把结果放进队列，这里统一取出来回调。
        队列空且没有在途任务时主动停泵，不在窗口销毁后留悬空回调。"""
        self._pump_id = None
        try:
            if not self.root.winfo_exists():
                return
        except Exception:
            return
        while True:
            try:
                token, done, result = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            if token == self.req_token:
                try:
                    done(result)
                except Exception:
                    self._log(traceback.format_exc())
        with _INFLIGHT_LOCK:
            busy = _INFLIGHT[0] > 0
        if busy or not self._ui_queue.empty():
            try:
                self._pump_id = self.root.after(60, self._pump)
            except Exception:
                self._pump_id = None

    def async_run(self, fn, done):
        if getattr(self, "_theme_rebuild", False):
            # 换颜色只是重建界面，不该顺手再发一次网络请求（R187）。
            try:
                done({"ok": False,
                      "error": "颜色换好了，想看最新的，点一下「重新取一次」。"})
            except Exception:
                self._log(traceback.format_exc())
            return
        token = self.req_token
        # 长辈连点「重新取一次」「再查一次」不该无限起线程；
        # 满了就直接回一句能看懂的提示，不再排队堆在后台。
        with _INFLIGHT_LOCK:
            if _INFLIGHT[0] >= MAX_INFLIGHT:
                busy = True
            else:
                _INFLIGHT[0] += 1
                busy = False
        if busy:
            try:
                done({"ok": False, "error": "同时在做的事有点多，请稍等一下再试。"})
            except Exception:
                self._log(traceback.format_exc())
            return

        def release():
            with _INFLIGHT_LOCK:
                _INFLIGHT[0] = max(0, _INFLIGHT[0] - 1)

        def run():
            try:
                try:
                    result = fn()
                except Exception as e:
                    self._log(traceback.format_exc())
                    # 把 worker 的原因传出去：联网取词库时填错网址、文件格式不对，
                    # 上游 friendly_net_error 会翻成长辈看得懂的一句话，别一律吞掉。
                    msg = tidy(str(e), 120) or "这一步没成功，请再试一次。"
                    result = {"ok": False, "error": msg}
                # 绝不在 worker 线程里碰 Tk：交给主线程 _pump 统一回调。
                self._ui_queue.put((token, done, result))
            finally:
                release()
        try:
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            release()
            self._log(traceback.format_exc())
            try:
                done({"ok": False, "error": "后台任务没能启动，请再试一次。"})
            except Exception:
                pass
            return
        # 只在主线程、只在真有任务时启动结果泵；空闲窗口不留悬空 after。
        if getattr(self, "_pump_id", None) is None:
            try:
                self._pump_id = self.root.after(30, self._pump)
            except Exception:
                self._pump_id = None

    # ------------------------------------------------------------ 搜索逻辑
    def _build_index(self):
        """预建检索索引：归一化词、别名、正文一次算好，查询时只做匹配。

        同时缓存「句中识别」用的归一化键（按长度降序），
        find_in_text 不必每次把 100+ 条词条重新归一化一遍。"""
        self._index = []
        self._match_keys = []
        self._suggest_cache = {}   # 词库变化时清空
        for e in self.all_entries:
            term = norm_cached(safe_text(e, "term"))
            aliases = []
            for a in (e.get("aliases") or []):
                if not isinstance(a, str):
                    continue
                n = norm_cached(a)
                if n:
                    aliases.append(n)
            hay = norm_cached(" ".join(safe_text(e, k) for k in INDEX_FIELDS))
            self._index.append((term, aliases, hay, e))
            # 与 search_local 统一：单字别名（词库里是「本 / 梗 / 刀」这类
            # 中文单字）也要能在一句话里认出来，重叠由 find_in_text 消解。
            keys = sorted({t for t in [term] + aliases if t},
                          key=len, reverse=True)
            self._match_keys.append(keys)

    def search_local(self, query):
        q = normalize_text(query)
        if not q:
            return []
        if not hasattr(self, "_index") or len(self._index) != len(self.all_entries):
            self._build_index()
        scored = []
        for term, aliases, hay, e in self._index:
            score = 0
            if q == term:
                score = 100
            elif any(q == a for a in aliases):
                score = 90
            elif q in term:
                score = 70
            elif any(q in a for a in aliases):
                score = 60
            elif q in hay:
                score = 30
            elif any(a in q for a in aliases if len(a) >= 2):
                score = 50
            if score:
                scored.append((score, e))
        scored.sort(key=lambda x: (
            -x[0], -LEVEL_WEIGHT.get(safe_text(x[1], "level"), 0),
            len(safe_text(x[1], "term")), safe_text(x[1], "term")))
        self.last_search_total = len(scored)
        return [e for _, e in scored[:SEARCH_LIMIT]]

    def find_in_text(self, text):
        """在一句话里找出本机词库能解释的词，并返回它在原句里的真实写法。

        归一化键由 _build_index 预先算好，这里只做字符串查找。"""
        flat, pos = normalized_spans(text)
        if not flat:
            return []
        if not hasattr(self, "_index") or len(self._index) != len(self.all_entries):
            self._build_index()
        raw = unicodedata.normalize("NFC", str(text or ""))
        found = []
        for keys, e in zip(self._match_keys, self.all_entries):
            for kk in keys:
                idx = flat.find(kk)
                if idx < 0:
                    continue
                s0, s1 = pos[idx], pos[idx + len(kk) - 1] + 1
                found.append((s0, s1, len(kk), raw[s0:s1], e))
                break
        found.sort(key=lambda x: (-x[2], x[0]))
        taken, out = [], []
        for s0, s1, _, surface, e in found:
            if any(not (s1 <= a or s0 >= b) for a, b in taken):
                continue
            taken.append((s0, s1))
            out.append((surface, e))
            if len(out) >= HIT_LIMIT:
                break
        return out

    def suggest_terms(self, query, limit=3):
        """本机词库没命中时，给几个「您是不是想找」的候选。

        纯本地 difflib 相似度计算，不联网；精确命中时不打扰用户。"""
        q = normalize_text(query)
        if len(q) < 2 or self.search_local(query):
            return []
        if not hasattr(self, "_index") or len(self._index) != len(self.all_entries):
            self._build_index()
        cache = getattr(self, "_suggest_cache", None)
        if cache is None:
            cache = self._suggest_cache = {}
        if q in cache:
            return cache[q]
        scored = []
        for (term, aliases, hay, e), keys in zip(self._index, self._match_keys):
            best = 0.0
            for k in keys:
                r = difflib.SequenceMatcher(None, q, k, autojunk=False).ratio()
                if r > best:
                    best = r
                if r >= 1.0:
                    best = 1.0
                    break
            if best >= FUZZY_CUTOFF:
                scored.append((best, safe_text(e, "term")))
        scored.sort(key=lambda x: (-x[0], x[1]))
        seen, out = set(), []
        for _, t in scored:
            if t in seen:
                continue
            seen.add(t)
            out.append(t)
            if len(out) >= limit:
                break
        cache[q] = out
        # 缓存只留最近 12 个没命中的查询，长期开着软件也不会越攒越多。
        if len(cache) > SUGGEST_CACHE_MAX:
            for k in list(cache)[:len(cache) - SUGGEST_CACHE_MAX]:
                cache.pop(k, None)
        return out


    # ------------------------------------------------------------ 朗读
    def speak(self, text):
        # 同一时间只朗读一段：长辈连点几下，不该叠起好几个系统语音。
        if getattr(self, "_speaking", False):
            messagebox.showinfo("正在朗读", "上一段还没读完，请稍等一下再点。")
            return
        if not self.settings.get("speak", True):
            messagebox.showinfo("朗读没开", "可以在「设置」里把朗读打开。")
            return
        text = tidy(sanitize_query(text, 600), 600)
        if not text:
            return

        def finish(msg):
            """回到主线程改状态栏；窗口可能已关掉，先确认控件还在。"""
            def cb():
                try:
                    if self.status_right.winfo_exists():
                        self.status_right.configure(text=msg)
                except Exception:
                    pass
            try:
                self.root.after(0, cb)
            except Exception:
                pass

        def run():
            ok = False
            tmp = speak_tmp_path()
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(text)
                ps = ("Add-Type -AssemblyName System.Speech; "
                      "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                      "$s.Rate = -1; "
                      "$t = Get-Content -LiteralPath '" + tmp.replace("'", "''") +
                      "' -Raw -Encoding UTF8; $s.Speak($t)")
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                               creationflags=0x08000000, timeout=90, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                ok = True
            except Exception:
                self._log(traceback.format_exc())
            finally:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except Exception:
                    pass
                self._speaking = False
            finish("朗读已结束" if ok else "这台电脑暂时没法朗读，看文字也一样清楚")
        self._speaking = True
        try:
            threading.Thread(target=run, daemon=True).start()
        except Exception:
            self._speaking = False
            self._log(traceback.format_exc())
        self.status_right.configure(text="正在朗读…（用系统自带的语音）")

    # ============================================================ 页面：首页
    def page_home(self):
        p = self.scroll()

        c = self.card(p, bg=CARD, padx=24, pady=20)
        self.L(c, "您好，慢慢看，不着急", "h1", fg=ACCENT_DARK, bg=CARD, wrap=800).pack(anchor="w")
        self.L(c,
               "孩子说的话听不懂，不是您落伍，是这些年新词实在太多、变得也快。\n"
               "这里把常听到的说法，用大白话讲一遍，还配上一个您熟悉的老比方。\n"
               "看懂就够了，不必学着说，更不用勉强自己喜欢。",
               "body", bg=CARD, wrap=800).pack(anchor="w", pady=(10, 0))

        c = self.card(p, bg=CARD)
        self.L(c, "遇到不懂的词，写在这里查一查", "h2", bg=CARD).pack(anchor="w")
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 8))
        ent = tk.Entry(row, font=self.F("h2"), bg=INPUT_BG, fg=INK, selectbackground=SEL_BG, selectforeground=SEL_FG, relief="solid",
                       bd=1, highlightthickness=0, insertbackground=INK)
        ent.pack(side="left", fill="x", expand=True, ipady=9, padx=(0, 12))
        ent.bind("<Return>", lambda e: self.show(self.page_search, sanitize_query(ent.get()), True))
        self.B(row, "查一查", lambda: self.show(self.page_search, sanitize_query(ent.get()), True),
               padx=24, pady=8).pack(side="left")
        self.L(c, "比如：yyds、搭子、电子榨菜、i人、谷子、扫码、刷单返利",
               "small", fg=SUB, bg=CARD).pack(anchor="w")
        ent.focus_set()

        self.section(p, "今天先看一条")
        c = self.card(p, bg=CARD_SOFT)
        e = self.current_daily() or {}
        self.L(c, safe_text(e, "term") or "（词库为空）", "h1", fg=ACCENT_DARK,
               bg=CARD_SOFT, wrap=800).pack(anchor="w")
        self.L(c, safe_text(e, "plain"), "body", bg=CARD_SOFT,
               wrap=800).pack(anchor="w", pady=(8, 12))
        r = tk.Frame(c, bg=CARD_SOFT)
        r.pack(anchor="w")
        self.B(r, "看详细", lambda: self.show(self.page_detail, e), padx=20, pady=7).pack(side="left")
        self.B(r, "换一条", self._change_daily, bg=CARD, fg=ACCENT_DARK,
               padx=20, pady=7).pack(side="left", padx=(10, 0))

        self.section(p, "按类别慢慢翻")
        grid = tk.Frame(p, bg=BG)
        grid.pack(fill="x", padx=24)
        cats = self.kb.get("categories", [])
        # 一次聚合出各类条数，别为每个分类把整份词库再走一遍。
        cat_count = {}
        for e in self.kb["entries"]:
            key = e.get("cat")
            cat_count[key] = cat_count.get(key, 0) + 1
        for i, cat in enumerate(cats):
            name = cat.get("name", "")
            n = cat_count.get(name, 0)
            col = darken(cat.get("color", ACCENT), 0.82)
            b = tk.Button(grid, text="%s\n%d 条" % (name, n), bg=col, fg=WHITE,
                          font=self.F("body"), relief="flat", bd=0, cursor="hand2",
                          activebackground=darken(col, 0.85), justify="left",
                          anchor="w", padx=16, pady=13,
                          command=lambda nm=name: self.show(self.page_category, nm))
            b.grid(row=i // 4, column=i % 4, sticky="nsew", padx=5, pady=5)
            grid.grid_columnconfigure(i % 4, weight=1)

        self.section(p, "还能这么用")
        c = self.card(p, bg=CARD)
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x")
        self.B(row, "这句话啥意思", lambda: self.show(self.page_translate),
               bg=GREEN, padx=20, pady=10).pack(side="left", padx=(0, 10))
        self.B(row, "年轻人在聊啥", lambda: self.show(self.page_hot),
               bg=BLUE, padx=20, pady=10).pack(side="left", padx=(0, 10))
        self.B(row, "全部词条", lambda: self.show(self.page_all),
               bg=CARD_SOFT, fg=ACCENT_DARK, padx=20, pady=10).pack(side="left")
        self.L(c, "把孩子发来的一句话贴进去，帮您顺成家常话；也可以看看年轻人在聊啥（需先打开联网）。",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=(12, 0))

        c = self.card(p, bg=GREEN_BG)
        state = "已开启，可查实时信息" if self.settings.get("online") else "没开，软件只在您这台电脑上找答案"
        self.L(c, "联网状态：" + state, "body", fg=GREEN, bg=GREEN_BG, wrap=800).pack(anchor="w")
        self.L(c, "本软件所有词条都存在本地包体里；要不要联网，完全由您在右上角决定。",
               "small", fg=SUB, bg=GREEN_BG, wrap=800).pack(anchor="w", pady=(6, 0))

    def daily_stamp(self, key):
        """日期 + 词库指纹：同一天换了词库也要重取，不能指着旧对象不放。"""
        first = (normalize_text(safe_text(self.all_entries[0], "term"))
                 if self.all_entries else "")
        return (key, len(self.all_entries), first)

    def current_daily(self, date_key=None):
        """「今天先看一条」按日期缓存：同一天不重抽，跨零点自动换新的。

        用户点过「换一条」后，当天仍保留所选；第二天日期键变化才重取。"""
        key = date_key or datetime.date.today().isoformat()
        stamp = self.daily_stamp(key)
        if self.daily is None or getattr(self, "daily_key", None) != stamp:
            self.daily = pick_daily(self.all_entries, key)
            self.daily_key = stamp
        return self.daily

    def _change_daily(self):
        """换一条：明确排除当前这条，避免连点两次看不出变化。"""
        if not self.all_entries:
            return
        cur = normalize_text(safe_text(self.daily, "term"))
        pool = [e for e in self.all_entries
                if normalize_text(safe_text(e, "term")) != cur]
        if pool:
            self.daily = random.choice(pool)
        self.daily_key = self.daily_stamp(datetime.date.today().isoformat())
        self.show(self.page_home)

    # ============================================================ 页面：搜索
    def page_search(self, query="", do_web=True):
        p = self.scroll()
        c = self.card(p, bg=CARD)
        self.L(c, "查一查", "h1", fg=ACCENT_DARK, bg=CARD).pack(anchor="w")
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 6))
        ent = tk.Entry(row, font=self.F("h2"), bg=INPUT_BG, fg=INK, selectbackground=SEL_BG, selectforeground=SEL_FG, relief="solid", bd=1)
        ent.insert(0, query or "")
        ent.pack(side="left", fill="x", expand=True, ipady=9, padx=(0, 12))
        ent.bind("<Return>", lambda e: self.show(self.page_search, sanitize_query(ent.get()), True))
        self.B(row, "查一查", lambda: self.show(self.page_search, sanitize_query(ent.get()), True),
               padx=24, pady=8).pack(side="left")
        self.L(c, "本机词库优先；打开联网后，会再帮您去网上看看别人怎么说。",
               "small", fg=SUB, bg=CARD).pack(anchor="w")

        q = sanitize_query(query)
        if not q:
            self.L(p, "在上边写个词，或者从首页的分类里慢慢翻。",
                   "body", fg=SUB, wrap=800).pack(anchor="w", padx=28, pady=24)
            return

        hits = self.search_local(q)
        self.section(p, search_heading(len(hits),
                                       getattr(self, "last_search_total", len(hits))))
        if hits:
            for e in hits:
                self._entry_row(p, e)
        else:
            c = self.card(p, bg=CARD_SOFT)
            self.L(c, "本机词库里暂时没收录「%s」。" % q, "body", bg=CARD_SOFT).pack(anchor="w")
            self.L(c, "新词总在冒出来，这很正常；打开联网就能去网上查，查到后还能收进小本本，以后不联网也能看。",
                   "small", fg=SUB, bg=CARD_SOFT).pack(anchor="w", pady=(6, 0))
            sug = self.suggest_terms(q)
            if sug:
                row = tk.Frame(c, bg=CARD_SOFT)
                row.pack(anchor="w", pady=(12, 0))
                self.L(row, "您是不是想找：", "small", fg=SUB,
                       bg=CARD_SOFT).pack(side="left")
                for t in sug:
                    self.B(row, t, lambda w=t: self.show(self.page_search, w, do_web),
                           bg=CARD, fg=ACCENT_DARK, key="small",
                           padx=12, pady=4).pack(side="left", padx=(6, 0))

        self.section(p, "网上怎么说", color=(BLUE if self.settings.get("online") else GRAY))
        holder = tk.Frame(p, bg=BG)
        holder.pack(fill="x", padx=24)
        if not self.settings.get("online"):
            cf = tk.Frame(holder, bg=CARD_SOFT, highlightbackground=LINE, highlightthickness=1)
            cf.pack(fill="x", pady=8)
            inn = tk.Frame(cf, bg=CARD_SOFT)
            inn.pack(fill="x", padx=20, pady=16)
            self.L(inn, "现在是离线模式，只看本机词库，没有发出任何网络请求。",
                   "body", bg=CARD_SOFT).pack(anchor="w")
            self.B(inn, "打开联网，去网上查「%s」" % q[:12], self._enable_and_search,
                   bg=GREEN, padx=18, pady=8).pack(anchor="w", pady=(12, 0))
        elif do_web:
            lab = self.L(holder, "正在从网上找「%s」的说法，稍等…" % q, "body", fg=SUB)
            lab.pack(anchor="w", pady=14)
            def done(r):
                for w in holder.winfo_children():
                    w.destroy()
                self._web_result(holder, r, q)
            self.async_run(lambda: net_tools.web_explain(q), done)
        else:
            self.L(holder, "点一下上边的「查一查」，就会去网上找最新说法。",
                   "small", fg=SUB).pack(anchor="w", pady=12)

    def _enable_and_search(self):
        q = ""
        try:
            q = self.current[1][0] if self.current and self.current[1] else ""
        except Exception:
            pass
        self._set_online(True)
        self.show(self.page_search, q, True)

    def _web_result(self, holder, r, q):
        if not r.get("ok"):
            cf = tk.Frame(holder, bg=CARD_SOFT, highlightbackground=LINE, highlightthickness=1)
            cf.pack(fill="x", pady=8)
            inn = tk.Frame(cf, bg=CARD_SOFT)
            inn.pack(fill="x", padx=20, pady=16)
            self.L(inn, "网上暂时没连上，本机的内容照样能看。", "h2", bg=CARD_SOFT).pack(anchor="w")
            self.L(inn, friendly_net_error(r.get("error", "")), "small",
                   fg=SUB, bg=CARD_SOFT).pack(anchor="w", pady=(6, 0))
            self.B(inn, "再试一次", lambda: self.show(self.page_search, q, True),
                   bg=GREEN, padx=16, pady=7).pack(anchor="w", pady=(10, 0))
            return

        card = tk.Frame(holder, bg=CARD, highlightbackground=BLUE_BORDER, highlightthickness=1)
        card.pack(fill="x", pady=8)
        inn = tk.Frame(card, bg=CARD)
        inn.pack(fill="x", padx=20, pady=16)
        self.L(inn, "来自 %s · 采集于 %s" % (
            tidy(safe_text(r, "source", "互联网"), 60) or "互联网",
            tidy(safe_text(r, "at"), 40)),
               "small", fg=BLUE, bg=CARD).pack(anchor="w")
        summary = tidy(r.get("summary", ""), 320)
        if summary:
            self.L(inn, summary, "body", bg=CARD, wrap=800).pack(anchor="w", pady=(10, 0))
        facts = [tidy(f, 130) for f in safe_str_list(r.get("facts"))]
        all_facts = [f for f in facts if len(f) > 14]
        facts = all_facts[:3]
        if facts:
            self.L(inn, "网上还提到：", "small", fg=SUB, bg=CARD).pack(anchor="w", pady=(12, 2))
            for f in facts:
                self.L(inn, "· " + f, "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=2)
            if len(all_facts) > len(facts):
                self.L(inn, "网上还提到别的说法，一共 %d 条，先给您看这 %d 条。" %
                       (len(all_facts), len(facts)), "small", fg=GRAY,
                       bg=CARD, wrap=800).pack(anchor="w", pady=(6, 0))
        self.L(inn, "网上的说法会变，仅供参考；拿不准的事，还是以官方说法为准。",
               "small", fg=GRAY, bg=CARD).pack(anchor="w", pady=(12, 0))
        row = tk.Frame(inn, bg=CARD)
        row.pack(anchor="w", pady=(12, 0))
        e = self._web_entry(q, r)
        self.B(row, "看这一条", lambda: self.show(self.page_detail, e),
               padx=18, pady=7).pack(side="left")
        self.B(row, "收进我的小本本", lambda: self._save_web(e),
               bg=GREEN, padx=18, pady=7).pack(side="left", padx=(10, 0))
        if r.get("url"):
            self.B(row, "在浏览器里看原文", lambda u=r["url"]: self._open_link(u),
                   bg=CARD_SOFT, fg=ACCENT_DARK, padx=18, pady=7).pack(side="left", padx=(10, 0))

    def _web_entry(self, q, r):
        return {
            "term": safe_text(r, "term") or q,
            "aliases": [],
            "cat": "网上查到的",
            "level": "实时信息",
            "plain": tidy(r.get("summary", ""), 320) or "网上找到了一些说法，点下边的原文看看。",
            "why": "",
            "analogy": "",
            "example": "",
            "reply": "",
            "attitude": "这是刚从网上找来的说法，看个大概、心里有数就好；网上的话变得快，不必全记住。",
            "source": "%s · %s" % (
                tidy(safe_text(r, "source", "互联网"), 60) or "互联网",
                tidy(safe_text(r, "at"), 40)),
            "web": r,
        }

    def _save_web(self, e):
        if self.add_to_notebook(e):
            messagebox.showinfo("收好了", "已存到本机「我的小本本」，以后不联网也能翻出来看。")
            self._refresh_chrome()
        else:
            if getattr(self, "notebook_error", ""):
                messagebox.showwarning("没能收好", self.notebook_error)
            else:
                messagebox.showinfo("已经在小本本里了", "这条之前收过啦。")

    def _entry_row(self, parent, e, cmd=None):
        f = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        f.pack(fill="x", padx=24, pady=5)
        inn = tk.Frame(f, bg=CARD)
        inn.pack(fill="x", padx=18, pady=12)
        head = tk.Frame(inn, bg=CARD)
        head.pack(fill="x")
        self.L(head, safe_text(e, "term"), "h2", fg=ACCENT_DARK, bg=CARD,
               wrap=560).pack(side="left")
        col = self.cat_colors.get(safe_text(e, "cat"), ACCENT)
        tk.Label(head, text=" " + tidy(safe_text(e, "cat"), 20) + " ",
                 bg=darken(col, 0.82), fg=WHITE, font=self.F("tiny"),
                 padx=8, pady=2).pack(side="left", padx=(10, 0))
        self.L(inn, tidy(safe_text(e, "plain"), 110), "body", bg=CARD,
               wrap=800).pack(anchor="w", pady=(6, 0))
        self.B(inn, "看详细", cmd or (lambda: self.show(self.page_detail, e)),
               bg=CARD_SOFT, fg=ACCENT_DARK, key="small", padx=14, pady=5).pack(anchor="e", pady=(6, 0))

    # ============================================================ 页面：详情
    def page_detail(self, e, back=None):
        p = self.scroll()
        top = tk.Frame(p, bg=BG)
        top.pack(fill="x", padx=24, pady=(14, 4))
        self.B(top, "← 返回", lambda: self.show(back[0], *back[1]) if back else self.show(self.page_home),
               bg=CARD_SOFT, fg=ACCENT_DARK, key="small", padx=14, pady=6).pack(side="left")
        self.B(top, "朗读这一条", lambda: self.speak(
            safe_text(e, "term") + "。" + safe_text(e, "plain") + " " + safe_text(e, "analogy")),
            bg=GREEN, key="small", padx=14, pady=6).pack(side="right")

        c = self.card(p, bg=CARD, padx=24, pady=20)
        self.L(c, safe_text(e, "term"), "title", fg=ACCENT_DARK, bg=CARD).pack(anchor="w")
        read_tip = safe_text(e, "read")
        if read_tip:
            self.L(c, "怎么念：" + read_tip, "small", fg=SUB, bg=CARD,
                   wrap=800).pack(anchor="w", pady=(4, 0))
        meta = "  ".join(x for x in (safe_text(e, "cat"), safe_text(e, "level"), safe_text(e, "source")) if x)
        if meta:
            self.L(c, meta, "small", fg=SUB, bg=CARD).pack(anchor="w", pady=(4, 0))
        self.L(c, safe_text(e, "plain"), "h1", fg=INK, bg=CARD, wrap=800).pack(anchor="w", pady=(16, 0))

        blocks = [
            ("为什么会这么说", "why", CARD),
            ("打个您熟悉的比方", "analogy", CARD_SOFT),
            ("他们可能这样说", "example", CARD),
            ("您可以这样接话", "reply", GREEN_BG),
        ]
        for title, key, bg in blocks:
            val = safe_text(e, key).strip()
            if not val:
                continue
            self.section(p, title, color=(GREEN if key == "reply" else ACCENT))
            c = self.card(p, bg=bg)
            self.L(c, val, "body", fg=INK, bg=bg, wrap=800).pack(anchor="w")

        attitude = safe_text(e, "attitude").strip()
        if attitude:
            self.section(p, "多说一句", color="#C98B4B")
            c = self.card(p, bg=WARN_BG)
            self.L(c, attitude, "body", fg=WARN_INK, bg=WARN_BG, wrap=800).pack(anchor="w")

        web = e.get("web") if isinstance(e.get("web"), dict) else {}
        web_facts = safe_str_list(web.get("facts"))
        if web_facts:
            self.section(p, "网上还这么说", color=BLUE)
            c = self.card(p, bg=CARD)
            for f in [tidy(x, 150) for x in web_facts[:3]]:
                if len(f) > 14:
                    self.L(c, "· " + f, "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=2)
            self.L(c, "来源：%s · 采集于 %s，仅供参考" % (
                safe_text(web, "source"), safe_text(web, "at")),
                   "tiny", fg=GRAY, bg=CARD).pack(anchor="w", pady=(8, 0))

        c = self.card(p, bg=CARD)
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x")
        term = safe_text(e, "term")
        if self.in_notebook(term):
            self.L(row, "✓ 已在我的小本本里，离线也能看", "small", fg=GREEN, bg=CARD).pack(side="left")
        elif self.in_local_kb(term):
            self.L(row, "✓ 本机词库里就有，不联网也能看", "small", fg=GREEN, bg=CARD).pack(side="left")
        else:
            self.B(row, "收进我的小本本", lambda: self._collect_from_detail(e, back),
                   bg=GREEN, padx=18, pady=7).pack(side="left")
        self.B(row, "再查别的词", lambda: self.show(self.page_search, "", False),
               bg=CARD_SOFT, fg=ACCENT_DARK, padx=18, pady=7).pack(side="right")

    # ============================================================ 页面：翻译
    def page_translate(self):
        p = self.scroll()
        c = self.card(p, bg=CARD)
        self.L(c, "这句话啥意思", "h1", fg=ACCENT_DARK, bg=CARD).pack(anchor="w")
        self.L(c, "把孩子发来的一句话贴在下边，帮您把里头的新词挑出来讲明白。",
               "body", bg=CARD, wrap=800).pack(anchor="w", pady=(8, 0))
        txt = tk.Text(c, font=self.F("body"), height=5, wrap="word", bg=INPUT_BG,
                      fg=INK, relief="solid", bd=1, spacing1=6, spacing2=6,
                      insertbackground=INK, selectbackground=SEL_BG,
                      selectforeground=SEL_FG)
        txt.pack(fill="x", pady=(14, 10))
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x")
        self.B(row, "帮我顺成家常话", lambda: self._do_translate(sanitize_sentence(txt.get("1.0", "end"))),
               padx=22, pady=9).pack(side="left")
        self.B(row, "清空", lambda: txt.delete("1.0", "end"),
               bg=CARD_SOFT, fg=ACCENT_DARK, padx=18, pady=9).pack(side="left", padx=(10, 0))
        self.L(c, "例子：今天 emo 了，找个饭搭子，边吃边刷电子榨菜，这剧 yyds",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=(10, 0))

        self.section(p, "顺出来的意思")
        self.trans_holder = tk.Frame(p, bg=BG)
        self.trans_holder.pack(fill="x", padx=24)
        self.L(self.trans_holder, "上边写句话，点一下按钮，结果就在这儿。",
               "small", fg=SUB).pack(anchor="w", pady=10)

    def _do_translate(self, text):
        h = self.trans_holder
        # 页面可能已被切走（后台回调、收藏后跳转等），此时结果容器已销毁；
        # 对失效的 Tk 路径调用 winfo_children 会抛 TclError，直接安静返回即可。
        try:
            if not h.winfo_exists():
                return
        except tk.TclError:
            return
        for w in h.winfo_children():
            w.destroy()
        if not text:
            self.L(h, "先在上边贴一句话吧。", "small", fg=SUB).pack(anchor="w", pady=10)
            return

        hits = self.find_in_text(text)
        if hits:
            self.L(h, "这句话里有 %d 个新词：" % len(hits), "h2", fg=ACCENT_DARK).pack(anchor="w", pady=(6, 8))
            for k, e in hits:
                f = tk.Frame(h, bg=CARD, highlightbackground=LINE, highlightthickness=1)
                f.pack(fill="x", pady=4)
                inn = tk.Frame(f, bg=CARD)
                inn.pack(fill="x", padx=16, pady=10)
                self.L(inn, k, "h2", fg=ACCENT_DARK, bg=CARD, wrap=300).pack(side="left", anchor="nw")
                self.L(inn, tidy(e.get("plain", ""), 90), "small", bg=CARD,
                       wrap=600).pack(side="left", padx=(14, 0))
            plain_sentence = replace_terms(text, hits)
            self.section(h, "连起来大概就是")
            c2 = tk.Frame(h, bg=GREEN_BG, highlightbackground=GREEN_BORDER, highlightthickness=1)
            c2.pack(fill="x", pady=6)
            inn2 = tk.Frame(c2, bg=GREEN_BG)
            inn2.pack(fill="x", padx=18, pady=14)
            self.L(inn2, plain_sentence, "body", fg=INK, bg=GREEN_BG, wrap=800).pack(anchor="w")
            self.L(inn2, "只是帮您顺一下，不是逐字翻译，看懂大意就好。",
                   "small", fg=SUB, bg=GREEN_BG, wrap=800).pack(anchor="w", pady=(8, 0))

            self.section(h, "可以这样回一句", color=GREEN)
            c3 = tk.Frame(h, bg=CARD, highlightbackground=LINE, highlightthickness=1)
            c3.pack(fill="x", pady=6)
            inn3 = tk.Frame(c3, bg=CARD)
            inn3.pack(fill="x", padx=18, pady=14)
            replies = [tidy(safe_text(e, "reply"), 160) for _, e in hits[:2]
                       if safe_text(e, "reply").strip()]
            replies = [r for r in replies if r]
            replies += ["「我在呢，慢慢说。」", "「听着挺有意思，回头你再教教我。」"]
            for r in replies[:3]:
                self.L(inn3, "· " + r, "body", bg=CARD, wrap=800).pack(anchor="w", pady=3)
        else:
            c = tk.Frame(h, bg=CARD_SOFT, highlightbackground=LINE, highlightthickness=1)
            c.pack(fill="x", pady=6)
            inn = tk.Frame(c, bg=CARD_SOFT)
            inn.pack(fill="x", padx=18, pady=16)
            self.L(inn, "这句里没有本机词库收录的新词。", "h2", bg=CARD_SOFT).pack(anchor="w")
            self.L(inn, "可能只是句普通家常话；也可能是刚冒出来的新说法，可以打开联网去网上查一查。",
                   "small", fg=SUB, bg=CARD_SOFT, wrap=800).pack(anchor="w", pady=(6, 0))

        self.section(h, "还想再查查", color=BLUE)
        c = tk.Frame(h, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        c.pack(fill="x", pady=6)
        inn = tk.Frame(c, bg=CARD)
        inn.pack(fill="x", padx=18, pady=14)
        if self.settings.get("online"):
            self.B(inn, "把这句话拿到网上查一查",
                   lambda: self.show(self.page_search, first_clause(text), True),
                   bg=BLUE, padx=18, pady=8).pack(anchor="w")
            self.L(inn, "会把这句话当成关键词，去实时网页里找找相关说法。",
                   "small", fg=SUB, bg=CARD).pack(anchor="w", pady=(8, 0))
        else:
            self.L(inn, "现在是离线模式。想连网查，点右上角的「联网：关」打开即可。",
                   "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w")

    # ============================================================ 页面：热榜
    def page_hot(self):
        p = self.scroll()
        c = self.card(p, bg=CARD)
        self.L(c, "年轻人在聊啥", "h1", fg=ACCENT_DARK, bg=CARD).pack(anchor="w")
        self.L(c, "打开联网后，这里会去取此刻的热搜和热门视频。看不懂的条目，点一下就能查意思。",
               "body", bg=CARD, wrap=800).pack(anchor="w", pady=(8, 0))
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 0))
        self.B(row, "重新取一次", lambda: self._load_hot(holder, force=True),
               bg=BLUE, padx=20, pady=8).pack(side="left")
        self.B(row, "回离线模式", self._go_offline, bg=CARD_SOFT, fg=ACCENT_DARK,
               padx=20, pady=8).pack(side="left", padx=(10, 0))

        holder = tk.Frame(p, bg=BG)
        holder.pack(fill="x", padx=24)
        if not self.settings.get("online"):
            row.pack_forget()   # 离线时不显示「重新取一次 / 回离线模式」
            cf = tk.Frame(holder, bg=CARD_SOFT, highlightbackground=LINE, highlightthickness=1)
            cf.pack(fill="x", pady=14)
            inn = tk.Frame(cf, bg=CARD_SOFT)
            inn.pack(fill="x", padx=20, pady=18)
            self.L(inn, "现在是离线模式，没有去网上取任何内容。", "h2", bg=CARD_SOFT).pack(anchor="w")
            self.L(inn, "这一页要看实时信息，得先联网。开关在右上角，随时可以再关掉。",
                   "body", bg=CARD_SOFT, wrap=800).pack(anchor="w", pady=(8, 0))
            self.B(inn, "打开联网", lambda: (self._set_online(True), self.show(self.page_hot)),
                   bg=GREEN, padx=22, pady=9).pack(anchor="w", pady=(14, 0))
            return
        self._load_hot(holder)

    def _set_online(self, v):
        old = bool(self.settings.get("online"))
        self.settings["online"] = bool(v)
        net_tools.set_network_enabled(bool(v))
        self.hot_cache = None
        self.hot_token += 1
        # 写盘失败时把内存状态一并退回：用户以为关了离线，重开却是「已联网」
        # 属于承诺级不一致。只有明确的 False 才回滚，兼容旧调用方的 None。
        if self.save_settings() is False:
            self.settings["online"] = old
            net_tools.set_network_enabled(old)
            self.settings_error = "设置没能存到本机，联网状态没改成，请检查文件夹是否只读。"
        else:
            self.settings_error = ""
        self._refresh_chrome()

    def _go_offline(self):
        self._set_online(False)
        messagebox.showinfo("已回到离线", "现在只用本机知识库，不会发出任何网络请求。")
        self.show(self.page_hot)

    def _load_hot(self, holder, force=False):
        # 离线时即使误触「重新取一次」，也绝不发请求
        if not self.settings.get("online"):
            return
        self.hot_token += 1
        my = self.hot_token
        for w in holder.winfo_children():
            w.destroy()
        if not force and self.hot_cache and (
                time.time() - self.hot_cache[0] < CACHE_TTL):
            self._render_hot(holder, self.hot_cache[1])
            return
        lab = self.L(holder, "正在从网上取此刻的热搜和热门视频，稍等…", "body", fg=SUB)
        lab.pack(anchor="w", pady=20)

        def done(r):
            if my != self.hot_token:
                return  # 已经重新取过 / 已回到离线，旧结果不再写进页面
            for w in holder.winfo_children():
                w.destroy()
            if safe_list(r.get("groups")):
                self.hot_cache = (time.time(), r)
            self._render_hot(holder, r)
        self.async_run(lambda: net_tools.hot_all(), done)

    def _render_hot(self, holder, r):
        groups = safe_list(r.get("groups"))
        if not groups:
            self.L(holder, "两个网上来源暂时都没连上，本机知识库照样能看。",
                   "body", fg=RED, wrap=800).pack(anchor="w", pady=14)
            if r.get("errors"):
                # 网上来源的错误明细可能混入 None / 数字，先转成文字再拼，
                # 免得一个脏字段让整页白屏。
                raw = r.get("errors")
                errs = [friendly_net_error(v) for v in raw
                        if v is not None and str(v).strip()] if isinstance(raw, list) else []
                if errs:
                    self.L(holder, tidy("；".join(dict.fromkeys(errs)), 180),
                           "small", fg=SUB).pack(anchor="w")
            return
        self.L(holder, "采集时间：%s（内容来自互联网，仅供参考，随时会变）" % r.get("at", ""),
               "small", fg=SUB).pack(anchor="w", pady=(12, 4))
        for g in groups:
            self.section(holder, g.get("source", "网上热榜"), color=BLUE)
            for i, item in enumerate(safe_list(g.get("items"))[:MAX_HOT_ITEMS], 1):
                title = tidy(safe_text(item, "title"), 200)
                if not title:
                    continue
                local = self.find_in_text(title)
                f = tk.Frame(holder, bg=CARD, highlightbackground=LINE, highlightthickness=1)
                f.pack(fill="x", pady=4)
                inn = tk.Frame(f, bg=CARD)
                inn.pack(fill="x", padx=16, pady=10)
                self.L(inn, "%2d. %s" % (i, title), "body", bg=CARD,
                       wrap=640).pack(side="left", anchor="w")
                right = tk.Frame(inn, bg=CARD)
                right.pack(side="right", padx=(10, 0))
                if local:
                    self.L(right, "本机有解释", "tiny", fg=GREEN, bg=CARD).pack(anchor="e")
                    self.B(right, "看解释",
                           lambda e=local[0][1]: self.show(self.page_detail, e, (self.page_hot, ())),
                           bg=GREEN, key="small", padx=12, pady=5).pack(anchor="e", pady=(4, 0))
                else:
                    _tag = tidy(safe_text(item, "tag", ""), 20)
                    if _tag:
                        self.L(right, _tag,
                               "tiny", fg=SUB, bg=CARD).pack(anchor="e")
                    self.B(right, "网上查一下", lambda t=title: self.show(self.page_search, sanitize_query(t), True),
                           bg=BLUE, key="small", padx=12, pady=5).pack(anchor="e", pady=(4, 0))
                u = safe_url(item.get("url", ""))
                if u:
                    self.B(right, "看原文", lambda link=u: self._open_link(link),
                           bg=CARD_SOFT, fg=ACCENT_DARK, key="tiny",
                           padx=10, pady=4).pack(anchor="e", pady=(4, 0))
            if safe_list(g.get("items")):
                self.L(holder, "点「网上查一下」会把标题当关键词去实时网页找说法；查到后可收进小本本。",
                       "small", fg=GRAY, wrap=800).pack(anchor="w", pady=(6, 12))

    # ============================================================ 页面：分类 / 全部
    def page_category(self, name):
        p = self.scroll()
        c = self.card(p, bg=CARD)
        col = darken(self.cat_colors.get(name, ACCENT), 0.82)
        self.L(c, name, "h1", fg=col, bg=CARD).pack(anchor="w")
        desc = next((x.get("desc", "") for x in self.kb.get("categories", [])
                     if x.get("name") == name), "")
        self.L(c, desc, "body", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=(6, 0))
        items = [e for e in self.kb["entries"] if e.get("cat") == name]
        # 收藏进小本本的同分类条目也要能在这里翻到，否则「明明收了却找不到」。
        items += [e for e in self.notebook if isinstance(e, dict)
                  and safe_text(e, "cat") == name]
        self.section(p, "共 %d 条" % len(items), color=col)
        for e in items:
            self._entry_row(p, e, lambda x=e: self.show(self.page_detail, x, (self.page_category, (name,))))

    def page_all(self, page=0):
        p = self.scroll()
        c = self.card(p, bg=CARD)
        self.L(c, "全部词条", "h1", fg=ACCENT_DARK, bg=CARD).pack(anchor="w")
        items = self.all_entries
        total = len(items)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = clamp_page(page, total, PAGE_SIZE)
        self.L(c, "本机 %d 条，另有小本本 %d 条，共 %d 条；每页 %d 条，现在是第 %d / %d 页。" %
               (len(self.kb["entries"]), len(self.notebook), total, PAGE_SIZE, page + 1, pages),
               "body", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=(6, 0))
        shown = items[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
        for e in shown:
            self._entry_row(p, e, lambda x=e: self.show(self.page_detail, x, (self.page_all, (page,))))
        nav = tk.Frame(p, bg=BG)
        nav.pack(fill="x", padx=24, pady=16)
        if page > 0:
            self.B(nav, "← 上一页", lambda: self.show(self.page_all, page - 1),
                   bg=CARD_SOFT, fg=ACCENT_DARK, padx=18, pady=8).pack(side="left")
        self.L(nav, "第 %d / %d 页" % (page + 1, pages), "small", fg=SUB).pack(side="left", padx=16)
        if page < pages - 1:
            self.B(nav, "下一页 →", lambda: self.show(self.page_all, page + 1),
                   padx=18, pady=8).pack(side="left")

    # ============================================================ 页面：设置
    def page_settings(self):
        p = self.scroll()

        self.section(p, "联网（由您决定）")
        c = self.card(p, bg=CARD)
        on = bool(self.settings.get("online"))
        self.L(c, "当前：" + ("已联网，可查实时信息" if on else "离线，只用本机内容"),
               "h2", fg=(GREEN if on else ACCENT_DARK), bg=CARD).pack(anchor="w")
        self.L(c, "关着的时候，软件一个网络请求都不会发；打开后，才会在您主动查询或点开热榜时去取公开网页。"
                  "所有网上内容都会标明来源和采集时间。",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w", pady=(8, 0))
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 0))
        self.B(row, "现在关掉联网" if on else "现在打开联网", self._toggle_from_settings,
               bg=(ACCENT_DARK if on else GREEN), padx=20, pady=9).pack(side="left")
        self.B(row, "测一下网络通不通", self._test_network, bg=BLUE,
               padx=20, pady=9).pack(side="left", padx=(10, 0))
        self.net_test_label = self.L(c, "", "small", fg=SUB, bg=CARD)
        self.net_test_label.pack(anchor="w", pady=(10, 0))

        self.section(p, "字大小")
        c = self.card(p, bg=CARD)
        self.L(c, "看着费眼就调大一点，改完立刻生效。", "small", fg=SUB, bg=CARD).pack(anchor="w")
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 0))
        for i, name in enumerate(("标准", "大（推荐）", "特大")):
            self.B(row, name, lambda v=i: self._set_scale(v),
                   bg=(ACCENT if self.scale == i else CARD_SOFT),
                   fg=(BTN_INK if self.scale == i else ACCENT_DARK),
                   padx=22, pady=9).pack(side="left", padx=(0, 10))

        self.section(p, "界面亮度")
        c = self.card(p, bg=CARD)
        cur_theme = theme_name(self.settings.get("theme"))
        self.L(c, "晚上觉得晃眼，就换成「夜里」：底色变暗、字变浅；"
                  "白天想亮亮堂堂，再点一下换回来。",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w")
        self.L(c, "现在是「白天」" if cur_theme == "light" else "现在是「夜里」",
               "body", fg=ACCENT_DARK, bg=CARD).pack(anchor="w", pady=(8, 0))
        self.B(c, "切到「夜里」" if cur_theme == "light" else "切回「白天」",
               lambda: self.set_theme("dark" if cur_theme == "light" else "light"),
               bg=(ACCENT_DARK if cur_theme == "light" else GREEN),
               padx=22, pady=10).pack(anchor="w", pady=(12, 0))

        self.section(p, "朗读")
        c = self.card(p, bg=CARD)
        sp = bool(self.settings.get("speak", True))
        self.L(c, "词条详情里有个「朗读这一条」按钮，用的是 Windows 自带的语音，不用装东西。",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w")
        self.B(c, "朗读：开（点此关闭）" if sp else "朗读：关（点此打开）",
               self._toggle_speak, bg=(GREEN if sp else CARD_SOFT),
               fg=(BTN_INK if sp else ACCENT_DARK), padx=20, pady=8).pack(anchor="w", pady=(12, 0))

        self.section(p, "我的小本本")
        c = self.card(p, bg=CARD)
        self.L(c, "收起来的词条都在本机，断网也能翻。也可以导成一份纯文本，用记事本看、打印或发给家里人。",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w")
        self.B(c, "导出成文本（%d 条）" % len(self.notebook), self._export_click,
               bg=GREEN, padx=20, pady=8).pack(anchor="w", pady=(12, 0))

        self.section(p, "从网上更新词库（可选）")
        c = self.card(p, bg=CARD)
        self.L(c, "如果您或家里人有一个放着词库文件的网址，填在这里可以把新词收进本机，之后离线也能看。",
               "small", fg=SUB, bg=CARD, wrap=800).pack(anchor="w")
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 0))
        url = tk.Entry(row, font=self.F("small"), bg=INPUT_BG, fg=INK, selectbackground=SEL_BG, selectforeground=SEL_FG, relief="solid", bd=1)
        url.insert(0, str(self.settings.get("wordbank_url", "") or "").strip())
        url.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 10))
        self.B(row, "取回来并存到本机", lambda: self._update_wordbank(url.get()),
               bg=BLUE, key="small", padx=16, pady=7).pack(side="left")
        self.L(c, "格式：一个词库文件，形如 {\"entries\": [{\"term\": \"…\", \"plain\": \"…\"}]}。"
                  "留空不填也完全不影响使用。",
               "tiny", fg=GRAY, bg=CARD, wrap=800).pack(anchor="w", pady=(8, 0))

        self.section(p, "本机包体在哪")
        c = self.card(p, bg=CARD)
        self.L(c, "软件本体：" + os.path.join(PKG_DIR, (os.path.basename(sys.executable)
                                                    if FROZEN else "app.py")),
               "small", fg=INK, bg=CARD, wrap=800).pack(anchor="w")
        self.L(c, "本地知识库：" + (self.kb_path or "（未找到）"),
               "small", fg=INK, bg=CARD, wrap=800).pack(anchor="w", pady=(6, 0))
        self.L(c, "我的资料：" + USER_DIR, "small", fg=INK, bg=CARD,
               wrap=800).pack(anchor="w", pady=(6, 0))
        row = tk.Frame(c, bg=CARD)
        row.pack(fill="x", pady=(12, 0))
        self.B(row, "打开包体所在文件夹", lambda: self._open_pkg(),
               padx=20, pady=8).pack(side="left")
        self.B(row, "打开我的资料", lambda: self._open_dir(USER_DIR),
               bg=CARD_SOFT, fg=ACCENT_DARK, padx=20, pady=8).pack(side="left", padx=(10, 0))

        self.section(p, "词库自检")
        c = self.card(p, bg=GREEN_BG)
        h = kb_health(self.kb)
        state = ("校验通过" if h["ok"]
                 else "有几处要注意：" + "；".join(h.get("friendly") or []))
        self.L(c, "本机词条 %d 条 / %d 类 / %d 个别名 · %s" %
               (h["entries"], h["categories"], h["aliases"], state),
               "body", fg=GREEN, bg=GREEN_BG, wrap=800).pack(anchor="w")
        self.L(c, "版本 %s · 词库文件：%s" % (h["version"], os.path.basename(self.kb_path) or "内置副本"),
               "small", fg=SUB, bg=GREEN_BG, wrap=800).pack(anchor="w", pady=(6, 0))
        if getattr(self, "kb_source_note", ""):
            self.L(c, self.kb_source_note, "small", fg=SUB, bg=GREEN_BG,
                   wrap=800).pack(anchor="w", pady=(6, 0))

        self.section(p, "关于")
        c = self.card(p, bg=CARD_SOFT)
        self.L(c, "%s %s · %s" % (APP_NAME, VERSION, APP_SUB),
               "h2", fg=ACCENT_DARK, bg=CARD_SOFT).pack(anchor="w")
        cats_txt = ("分在 " + "、".join(self.cat_names[:4]) +
                    " 等 %d 类里" % len(self.cat_names)
                    if self.cat_names else "词库正用着备用副本，内容可能少一些")
        self.L(c, ABOUT_DESC % (len(self.kb["entries"]), cats_txt),
               "small", fg=SUB, bg=CARD_SOFT, wrap=800).pack(anchor="w", pady=(10, 0))
        self.L(c, ABOUT_SOURCES,
               "tiny", fg=GRAY, bg=CARD_SOFT, wrap=800).pack(anchor="w", pady=(10, 0))

    def _export_click(self):
        path = self.export_notebook()
        if path:
            messagebox.showinfo("导出好了", "已存到：\n%s" % path)
            self._open_dir(USER_DIR)
        else:
            messagebox.showwarning("没能导出", "请检查「我的资料」文件夹是否可写。")

    def _toggle_from_settings(self):
        self._set_online(not bool(self.settings.get("online")))
        self.show(self.page_settings)

    def _test_network(self):
        if not self.settings.get("online"):
            self.net_test_label.configure(text="现在是离线模式。要测网络，请先把联网打开。")
            return
        self._nettest_token = getattr(self, "_nettest_token", 0) + 1
        my = self._nettest_token
        self.net_test_label.configure(text="正在测…")
        def done(r):
            if my != getattr(self, "_nettest_token", 0):
                return          # 又点了一次，旧结果不再覆盖新结果
            ok, msg = network_result(r)
            try:
                if self.net_test_label.winfo_exists():
                    self.net_test_label.configure(text=("✓ " if ok else "× ") + msg,
                                                  fg=(GREEN if ok else RED))
            except Exception:
                pass
        self.async_run(lambda: net_tools.check_network(), done)

    def _toggle_theme(self):
        """顶栏一键切亮度，不用再钻进设置页（R226）。"""
        cur = theme_name(self.settings.get("theme"))
        self.set_theme("dark" if cur == "light" else "light")

    def set_theme(self, name):
        """切换白天 / 夜里：换掉全局配色后重建整个窗口。
        控件都在运行时读模块级颜色名，重建一次即可整页生效。"""
        name = apply_theme(name)
        self.settings["theme"] = name
        self.settings["theme_auto"] = False
        saved = self.save_settings()
        if not saved:
            # R268：写盘失败要明说，否则这次换了色、下次打开又回旧亮度。
            try:
                self._warn("亮度没能记住",
                           "这次切换已经生效，但没能存到本机；下次打开可能还是"
                           "原来的亮度。检查一下文件夹是不是只读。")
            except Exception:
                pass
        drafts = self._collect_drafts()
        scroll_at = 0.0
        try:
            cv0 = self.active_canvas
            if cv0 is not None and cv0.winfo_exists():
                scroll_at = cv0.yview()[0]
        except Exception:
            pass
        self._cancel_pump()
        # R248：整窗重建前先撤掉浮层引用，别留着已销毁控件。
        try:
            self._notice = None
        except Exception:
            pass
        try:
            for w in self.root.winfo_children():
                w.destroy()
        except Exception:
            pass
        self._fonts = {}
        self.nav_items = []
        self._chrome_font_widgets = []
        self._theme_rebuild = True
        self._build_window()
        self._build_chrome()
        cur = self.current or (self.page_home, ())
        self.show(cur[0], *cur[1])
        self._restore_drafts(drafts)
        if scroll_at > 0:
            try:
                self.root.update_idletasks()
                cv = self.active_canvas
                if cv is not None and cv.winfo_exists():
                    cv.yview_moveto(scroll_at)
            except Exception:
                pass
        if not saved:
            try:
                self.status_right.configure(
                    text="颜色换好了，但没存到本机；下次打开会回到白天")
            except Exception:
                pass
        self._theme_rebuild = False
        return name

    def _collect_drafts(self):
        """重建窗口前记下还没提交的输入，按控件顺序保存（R184）。"""
        out = []
        def grab(w):
            for k in w.winfo_children():
                try:
                    if isinstance(k, tk.Text):
                        out.append((tk.Text, k.get("1.0", "end-1c")))
                    elif isinstance(k, tk.Entry):
                        out.append((tk.Entry, k.get()))
                except Exception:
                    pass
                grab(k)
        try:
            grab(self.content)
        except Exception:
            pass
        return out

    def _restore_drafts(self, drafts):
        """重建后按同样顺序把草稿填回新控件，换颜色不丢字。"""
        if not drafts:
            return
        fresh = []
        def gather(w):
            for k in w.winfo_children():
                if isinstance(k, (tk.Entry, tk.Text)):
                    fresh.append(k)
                gather(k)
        try:
            gather(self.content)
            used = set()
            for cls, val in drafts:
                if not val:
                    continue
                for i, k in enumerate(fresh):
                    if i in used or not isinstance(k, cls):
                        continue
                    used.add(i)
                    if isinstance(k, tk.Text):
                        k.insert("1.0", val)
                    else:
                        k.insert(0, val)
                    break
        except Exception:
            self._log(traceback.format_exc())

    def _set_scale(self, v):
        self.scale = clamp_scale(v)
        self._refresh_chrome_fonts()
        self.save_settings()
        self.show(self.page_settings)

    def _toggle_speak(self):
        self.settings["speak"] = not bool(self.settings.get("speak", True))
        self.save_settings()
        self.show(self.page_settings)

    def _update_wordbank(self, raw):
        if getattr(self, "_wordbank_busy", False):
            messagebox.showinfo("正在取", "上一次还没取完，稍等一下再点。")
            return
        raw = str(raw or "").strip()
        if not raw:
            messagebox.showinfo("没填网址", "这一项可以空着，软件本来就能离线用。")
            return
        url = safe_url(raw)
        if not url:
            messagebox.showwarning("这个网址用不了",
                                   "这里只认 http:// 或 https:// 开头的网址。\n"
                                   "您填的地址不是这两种，本机词库不受影响。")
            return
        self.settings["wordbank_url"] = url
        self.save_settings()
        if not self.settings.get("online"):
            messagebox.showinfo("需要先联网", "请先打开联网，再来取词库。")
            return
        def done(r):
            if isinstance(r, dict):
                messagebox.showwarning("没取到",
                                       friendly_net_error(safe_text(r, "error")))
                return
            if isinstance(r, list) and r:
                added = self.add_to_notebook_batch(r)
                messagebox.showinfo("取回来了",
                                    "新增 %d 条到本机小本本，共收到 %d 条。以后不联网也能看。" %
                                    (added, len(r)))
                self.show(self.page_settings)
            else:
                messagebox.showwarning("没取到", "这个文件里没有可用词条，本机词库不受影响。")
        self._wordbank_token = getattr(self, "_wordbank_token", 0) + 1
        my = self._wordbank_token
        self._wordbank_busy = True

        def wrapped_done(r):
            self._wordbank_busy = False
            if my != self._wordbank_token:
                return
            done(r)
        self.async_run(lambda: net_tools.fetch_wordbank(url), wrapped_done)

    def _open_link(self, url):
        """点「看原文」的统一入口：先验网址，再打开；没默认浏览器也好好说话。"""
        u = safe_url(url)
        if not u:
            self._warn("这个链接不太对", "这条网上内容的链接没通过安全检查，我就不打开了。")
            return
        try:
            opened = webbrowser.open(u)
            if opened is False:
                self._warn("没能打开浏览器",
                           "这台电脑好像还没设置默认浏览器。您也可以先记下标题，"
                           "回头让孩子帮着找来看。")
        except Exception:
            self._warn("没能打开浏览器",
                       "这台电脑好像还没设置默认浏览器。您也可以先记下标题，"
                       "回头让孩子帮着找来看。")

    def _warn(self, title, msg):
        try:
            messagebox.showwarning(title, msg)
        except Exception:
            pass

    def _open_pkg(self):
        # 开发态主程序在 src/app.py；把 app.py 直接拼到包体根目录会指向
        # 一个根本不存在的文件，「打开文件所在的位置」就白点了。
        path = (os.path.join(PKG_DIR, os.path.basename(sys.executable)) if FROZEN
                else os.path.abspath(__file__))
        try:
            subprocess.Popen(["explorer", "/select," + os.path.normpath(path)])
        except Exception:
            self._open_dir(PKG_DIR)

    def _open_dir(self, d):
        """打开本机文件夹：绝不把不存在的 file:// 地址丢给浏览器。
        那样会弹出「找不到文件」页面，长辈会误以为联网坏了。"""
        if not os.path.isdir(d):
            self._warn("没能打开文件夹",
                       "这个文件夹暂时找不到，可能挪到别处了。也可以在「设置」里"
                       "把路径记下来，回头让孩子帮着找。")
            return
        try:
            os.startfile(d)
        except Exception:
            self._warn("没能打开文件夹",
                       "这台电脑暂时没法打开文件夹。也可以在「设置」里把路径记下来，"
                       "回头让孩子帮着找。")

    def _on_close(self):
        net_tools.set_network_enabled(False)
        self._cancel_pump()
        self.save_settings()
        self.root.destroy()


# ================================================================ 入口
_SINGLE_HANDLE = [None]


def single_instance_lock():
    """Windows 命名互斥体：只让一个窗口运行，避免两份小本本互相覆盖。"""
    import ctypes
    from ctypes import wintypes
    # use_last_error 让 ctypes 在每次调用后保存线程专属的 LastError，
    # 避免中间任意 Win32 调用把「已经开着」的判定冲掉。
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    k.CreateMutexW.restype = wintypes.HANDLE
    h = k.CreateMutexW(None, False, "Local\\DaigouBridge.SingleInstance")
    if not h:
        return True          # 拿不到句柄时不拦用户，宁可退化也别开不了软件
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        k.CloseHandle(h)
        return False
    _SINGLE_HANDLE[0] = h           # 持有到进程结束
    return True


def _selftest_body():
    """打包后自检：不开窗口，只验证数据、检索与路径"""
    out = []
    out.append("frozen=%s" % FROZEN)
    out.append("pkg_dir=%s" % PKG_DIR)
    out.append("user_dir=%s" % USER_DIR)
    found = None
    for p in kb_candidates():
        if os.path.exists(p):
            found = p
            break
    out.append("knowledge_file=%s" % found)
    if not found:
        out.append("RESULT=FAIL")
        return "\n".join(out)
    with open(found, "r", encoding="utf-8") as f:
        d = json.load(f)
    out.append("entries=%d" % len(d.get("entries", [])))
    out.append("categories=%d" % len(d.get("categories", [])))
    sample = ["yyds", "搭子", "电子榨菜", "刷单返利", "边界感"]
    app = object.__new__(App)
    app.all_entries = d["entries"]
    for s in sample:
        out.append("search[%s]=%d" % (s, len(app.search_local(s))))
    out.append("selftest_ok=%s" % (len(d.get("entries", [])) > 50))
    out.append("RESULT=PASS" if len(d.get("entries", [])) > 50 else "RESULT=FAIL")
    return "\n".join(out)


def selftest():
    """自检整体兜底：词库损坏等异常也要留下 RESULT=FAIL，不能让 EXE 静默退出。"""
    try:
        return _selftest_body()
    except Exception as e:
        return "\n".join(["frozen=%s" % FROZEN,
                          "error=%s: %s" % (type(e).__name__, str(e)[:120]),
                          "RESULT=FAIL"])


def nettest():
    """构建期用的联网自检：只在显式传 --nettest 时才会发请求"""
    was_online = net_tools.network_enabled()
    net_tools.set_network_enabled(True)
    lines = []
    ok, msg = net_tools.check_network()
    lines.append("network=%s %s" % (ok, msg))
    r = net_tools.web_explain("电子榨菜")
    lines.append("web_explain_ok=%s" % r.get("ok"))
    lines.append("web_source=%s" % r.get("source", ""))
    lines.append("web_summary=%s" % tidy(r.get("summary", ""), 100))
    h = net_tools.hot_all()
    lines.append("hot_groups=%d" % len(h.get("groups", [])))
    for g in h.get("groups", []):
        lines.append("hot[%s]=%d" % (g.get("source", ""), len(g.get("items", []))))
    lines.append("RESULT=%s" % ("PASS" if (ok and r.get("ok") and h.get("groups")) else "WARN"))
    net_tools.set_network_enabled(was_online)
    return "\n".join(lines)


def version_line():
    return "%s %s · %s" % (APP_NAME, VERSION, APP_SUB)


def main():
    if "--version" in sys.argv:
        # 命令行入口必须能立刻返回；弹窗会让脚本和自动化卡在模态框上。
        print(version_line())
        return 0
    if "--selftest" in sys.argv or "--nettest" in sys.argv:
        text = selftest() if "--selftest" in sys.argv else nettest()
        name = "自检结果.txt" if "--selftest" in sys.argv else "联网自检.txt"
        try:
            with open(os.path.join(USER_DIR, name), "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:
            pass
        print(text)
        return 0 if "RESULT=PASS" in text else 1
    if not single_instance_lock():
        # R262：自动化 / 验证路径设 BRIDGE_QUIET=1 时只打印，绝不弹系统框；
        # 用户自己双击第二次仍照常看到原来那句提示。
        if os.environ.get("BRIDGE_QUIET") == "1":
            print("代沟桥已经开着了，回到原来那个窗口接着看就行。")
        else:
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(
                    0, "代沟桥已经开着了，回到原来那个窗口接着看就行。", "代沟桥", 0x40)
            except Exception:
                print("代沟桥已经开着了，回到原来那个窗口接着看就行。")
        return 0
    try:
        root = tk.Tk()
    except Exception as e:
        print("无法启动图形界面：%s" % e)
        return 1
    app = App(root)

    def on_error(exc, val, tb):
        app._log("".join(traceback.format_exception(exc, val, tb)))
        if error_popup_due(_ERR_POPUP_STATE):
            messagebox.showerror("出了点小问题", "刚才那一步没成功，已记到日志里；软件还能继续用。")
    root.report_callback_exception = on_error
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
