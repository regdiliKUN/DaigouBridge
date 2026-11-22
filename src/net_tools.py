# -*- coding: utf-8 -*-
"""
联网模块 —— 代沟桥

设计原则：
1. 只有在用户主动打开「联网」开关时，主程序才会调用本模块的函数；
   关闭时软件完全是离线的，不会发出任何一个网络请求。
2. 所有请求都带超时，任何一处失败都会自动换下一个来源；
   全部失败也不影响软件使用，主程序会退回本地知识库。
3. 展示的所有网上内容都会标明来源与抓取时间，并注明「仅供参考」。

数据来源（均为公开页面，无需账号与密钥）：
  - 搜狗移动搜索 / 头条搜索 / 维基百科：查新词的网上解释
  - 百度热搜、哔哩哔哩热门：看此刻年轻人正在聊什么
  - 自定义 URL（用户自己填）：在线更新本地词库
"""
import urllib.request
import urllib.parse
import urllib.error
import ssl
import re
import html as html_lib
import json
import time
import datetime
import concurrent.futures
import unicodedata
import ipaddress
import threading

# 全局离线闸门：用户关掉联网后，连「已经在途」的任务也不该再取数。
# 默认放行，只有 App 明确收紧；自检与构建期联网工具不受隐式影响。
_NETWORK_GATE = [True]
_NETWORK_LOCK = threading.Lock()


def set_network_enabled(v):
    with _NETWORK_LOCK:
        _NETWORK_GATE[0] = bool(v)


def network_enabled():
    with _NETWORK_LOCK:
        return _NETWORK_GATE[0]


def _offline_guard():
    if not network_enabled():
        raise RuntimeError("现在没开联网，就不去取网上的内容了")


UA_PC = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 "
             "Mobile/15E148 Safari/604.1")

MAX_RESPONSE = 1_500_000   # 单次响应最多读多少字节，防止超大页面拖垮窗口

# 方向符、零宽字符、软连字符等「看不见却会改变文字顺序」的字符
INVISIBLE_RE = re.compile(
    "[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\u034f\u061c\u180e]")


def _public_host(host):
    """拦掉环回 / 内网 / 链路本地 / 云元数据地址。
    本机小工具不该被网页内容牵着去访问用户内网。"""
    h = str(host or "").strip("[]").lower().rstrip(".")
    if (not h or h in ("localhost", "localhost.localdomain")
            or h.endswith(".localhost") or h.endswith(".internal")
            or h.endswith(".local")):
        return False
    try:
        ip = ipaddress.ip_address(h)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local
                    or ip.is_reserved or ip.is_multicast or ip.is_unspecified)
    except ValueError:
        return True          # 普通域名交给后续协议/格式校验


def safe_http_url(url):
    """只放行规范化的 http/https 网址：界面与词库下载共用这一份白名单。"""
    s = str(url or "").strip()
    if not s or len(s) > 2000:
        return ""
    if any(ch in s for ch in "\r\n\t\\") or any(
            ord(ch) < 0x20 or ord(ch) == 0x7f for ch in s):
        return ""
    try:
        p = urllib.parse.urlparse(s)
        if p.scheme.lower() not in ("http", "https") or not p.netloc:
            return ""
        if "@" in p.netloc or p.username or p.password:
            return ""
        if not p.hostname or any(ch.isspace() for ch in p.netloc):
            return ""
        if not _public_host(p.hostname):
            return ""
        try:
            if p.port is not None and not (0 < p.port < 65536):
                return ""
        except ValueError:
            return ""
        return urllib.parse.urlunparse((
            p.scheme.lower(), p.netloc.lower(), p.path or "/",
            p.params, p.query, p.fragment))
    except Exception:
        return ""


def clean_term(text, limit=60, lower=True):
    """查询词统一净化：全角转半角、去方向符/零宽字符/控制符、折叠空白、限长。

    本地查词与联网查词共用这一套口径，避免「界面上看着是一个词、
    发给搜索引擎的却是另一个带隐藏字符的词」。"""
    s = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", str(text or "")))
    s = INVISIBLE_RE.sub("", s)
    s = re.sub(r"[\x00-\x1f\x7f]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if lower:
        s = s.lower()
    return s[:limit]


# 只读取公开页面，不传输任何个人数据；默认完整校验证书与域名
_CTX = ssl.create_default_context()
# 极少数网络环境证书链不全时，仅在「明确的证书错误」下显式降级一次
_CTX_LOOSE = ssl.create_default_context()
_CTX_LOOSE.check_hostname = False
_CTX_LOOSE.verify_mode = ssl.CERT_NONE

NAV_WORDS = (
    "加载中", "立即打开", "相关搜索", "大家还在搜", "搜索", "更多小工具",
    "分享至", "QQ浏览器", "搜狗百科", "参考全网资料", "AI生成", "仅供参考",
    "打开APP", "APP内打开", "全部 视频 资讯", "查看更多", "大家都在搜",
    "网页", "图片", "视频", "资讯", "百科", "翻译", "汉语", "应用", "微信",
    "广告", "登录", "下载", "反馈", "举报", "上一篇", "下一篇",
)
# 只有这类成句的套话才适合按「开头」判断；两字常用词一律不做子串匹配，
# 否则「微信支付新规」这样的真实热搜会被误杀。
NAV_PREFIX = tuple(w for w in NAV_WORDS if len(w) >= 4)


def _han_score(text):
    """给解码结果打分：CJK 汉字加分，私用区/假名/替换符减分。
    双字节编码互相都能「解成功」，但误解码常冒出假名或私用区字符，用它择优。"""
    score = 0
    for ch in text:
        o = ord(ch)
        if ch == "\ufffd" or 0xE000 <= o <= 0xF8FF:
            score -= 3
        elif 0x3040 <= o <= 0x30FF:      # 假名：中文站点罕见，多为误解码
            score -= 2
        elif 0x4E00 <= o <= 0x9FFF:
            score += 1
    return score


def decode_body(raw, ctype=""):
    """按 Content-Type 声明解码响应体；国标站点错标/漏标编码时按国标系回退。

    抽成纯函数后可用离线字节样本回归（GBK/Big5 页面不必真联网就能测）。
    gb18030 与 big5 都能「解成功」对方的字节，故按汉字得分择优，避免乱码。"""
    m = re.search(r"charset=([\w-]+)", ctype or "", re.I)
    enc = m.group(1) if m else "utf-8"
    try:
        text = raw.decode(enc)
        if "\ufffd" not in text:
            return text
    except (LookupError, UnicodeDecodeError):
        pass
    best, best_score = None, None
    for cand in ("utf-8", "gb18030", "big5"):
        try:
            alt = raw.decode(cand)
        except (LookupError, UnicodeDecodeError):
            continue
        if "\ufffd" in alt:
            continue
        sc = _han_score(alt)
        if best_score is None or sc > best_score:
            best, best_score = alt, sc
    return best if best is not None else raw.decode("utf-8", "ignore")


def _get(url, ua=UA_PC, timeout=8, extra=None, verify=True, max_bytes=None):
    headers = {
        "User-Agent": ua,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
        "Accept-Encoding": "identity",
    }
    if extra:
        headers.update(extra)
    req = urllib.request.Request(url, headers=headers)
    ctx = _CTX if verify else _CTX_LOOSE
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            # 初始网址过了白名单，跳转后的地址也要过；否则 302 能把我们牵到内网。
            final = str(getattr(resp, "geturl", lambda: url)() or url)
            if not safe_http_url(final):
                raise ValueError("网页跳到了不安全的地址，已跳过这条内容")
            if getattr(resp, "status", 200) != 200:
                raise RuntimeError("网页返回状态 %s" % resp.status)
            cap = MAX_RESPONSE if max_bytes is None else max(
                1, min(int(max_bytes), MAX_RESPONSE))
            raw = resp.read(cap + 1)
            # 探网只取一小段，读到上限是正常情况，不该误报「网页太大」；
            # 只有正常取数（未指定上限）才把超大页面挡下来。
            if len(raw) > cap and max_bytes is None:
                raise ValueError("网页内容超过 %d 字上限，已停止读取" % cap)
            raw = raw[:cap]
            text = decode_body(raw, resp.headers.get("Content-Type", ""))
            if not text.strip():
                raise ValueError("响应体为空: " + final)
            return text
    except urllib.error.URLError as e:
        # 证书核对失败就是失败：悄悄关掉校验等于把「来源可信」让给中间人。
        # 《使用说明》写明了会核对证书，这里必须如实放弃这一条来源。
        if verify and isinstance(getattr(e, "reason", None), ssl.SSLCertVerificationError):
            raise RuntimeError("这个网站的安全证书没通过核对，已跳过这条来源")
        raise

def _strip_tags(s):
    # 先还原实体再去标签：否则 &lt;b&gt; 会变成界面上看得见的 <b>。
    s = html_lib.unescape(str(s))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _clean_page(h):
    h = re.sub(r"<script\b.*?</script>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<style\b.*?</style>", " ", h, flags=re.S | re.I)
    return _strip_tags(h)


def _sentences(text, min_len=12, max_len=160):
    parts = re.split(r"[。！？!?；;\n]+", text)
    out = []
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip(" 　·-—…|")
        if len(p) < min_len or len(p) > max_len:
            continue
        if p in NAV_WORDS or (any(w in p for w in NAV_PREFIX) and len(p) < 30):
            continue
        if re.fullmatch(r"[\d\W_]+", p):
            continue
        out.append(p)
    return out


def _dedup(seq, limit):
    """按「去掉标点空白后的正文」去重，避免同一句只差一个叹号就重复展示。"""
    seen, out = set(), []
    for x in seq:
        k = re.sub(r"[\s\W_]+", "", str(x))[:40]
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(x)
        if len(out) >= limit:
            break
    return out

def _stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def _short_error(err, limit=160):
    s = re.sub(r"\s+", " ", str(err or "")).strip()
    return s[:limit] + ("…" if len(s) > limit else "")


def _ok(source, summary, facts, query, url=""):
    # 成功与失败共用同一套键；term 与收藏词条名走同一个截断口径。
    return {
        "ok": True,
        "source": source,
        "summary": summary.strip(),
        "facts": _dedup([f for f in facts if f and f != summary.strip()], 4),
        "query": query,
        "term": str(query or ""),
        "url": url,
        "at": _stamp(),
        "error": "",
    }


def _fail(err):
    return {"ok": False, "source": "", "summary": "", "facts": [],
            "query": "", "term": "", "url": "", "at": _stamp(),
            "error": _short_error(err)}


# ---------------------------------------------------------------- 来源 1/2/3
def _from_sogou(query, term, timeout):
    url = "https://m.sogou.com/web/searchList.jsp?keyword=" + urllib.parse.quote(query)
    h = _get(url, UA_MOBILE, timeout)
    page = _clean_page(h)
    if len(page) < 120:
        raise RuntimeError("搜索页返回内容过少")

    summary = ""
    m = re.search(r"参考全网资料总结(.+?)(?:AI生成|仅供参考|QQ浏览器内打开)", page)
    if m:
        summary = m.group(1).strip(" 　·")
    if not summary:
        # 没有 AI 摘要时，取正文中含该词、且像解释的句子
        cands = [s for s in _sentences(page) if term.lower() in s.lower() and len(s) > 18]
        summary = cands[0] if cands else ""

    facts = []
    for t in re.findall(r"<h3[^>]*>(.*?)</h3>", h, re.S):
        t = _strip_tags(t)
        if len(t) > 8 and not any(w in t for w in ("大家还在搜", "相关搜索")):
            facts.append(t)
    for s in _sentences(page):
        if term.lower() in s.lower() and any(w in s for w in ("指", "是", "意思", "指的就是", "表示")):
            facts.append(s)

    if not summary and not facts:
        raise RuntimeError("搜索页未解析出有效内容")
    return _ok("搜狗搜索 · 实时网页", summary, facts, query, url)


def _from_toutiao(query, term, timeout):
    url = "https://so.toutiao.com/search?keyword=" + urllib.parse.quote(query)
    h = _get(url, UA_PC, timeout)
    page = _clean_page(h)
    if len(page) < 120:
        raise RuntimeError("搜索页返回内容过少")
    sents = _sentences(page)
    cands = [s for s in sents if term.strip(" \"“”").lower() in s.lower() and len(s) > 20]
    summary = cands[0] if cands else (sents[0] if sents else "")
    facts = [s for s in sents if len(s) > 20 and term.strip(" \"“”") in s][1:6]
    if not summary:
        raise RuntimeError("搜索页未解析出有效内容")
    return _ok("头条搜索 · 实时网页", summary, facts, query, url)


def _from_wiki(query, term, timeout):
    api = ("https://zh.wikipedia.org/w/api.php?action=query&list=search&format=json"
           "&srlimit=4&srsearch=" + urllib.parse.quote(term))
    d = json.loads(_get(api, UA_PC, timeout))
    hits = d.get("query", {}).get("search", [])
    facts = []
    for hit in hits:
        txt = _strip_tags(hit.get("snippet", ""))
        txt = re.sub(r"\s+", " ", txt).strip()
        if txt:
            facts.append((hit.get("title", "") + "：" + txt) if hit.get("title", "") else txt)
    if not facts:
        raise RuntimeError("百科没有相关条目")
    return _ok("维基百科 · 实时查询", facts[0], facts[1:], query,
               "https://zh.wikipedia.org/w/api.php")


def _parallel_run(jobs, budget):
    """daemon 线程并发取数：ThreadPoolExecutor 的 worker 会被解释器退出时 join，
    关窗后进程能挂到网络超时结束。改用 daemon 线程 + 事件等待，不拖住退出。"""
    results = [None] * len(jobs)
    events = [threading.Event() for _ in jobs]

    def wrap(i, fn):
        try:
            results[i] = ("ok", fn())
        except Exception as e:
            results[i] = ("err", e)
        finally:
            events[i].set()

    threads = [threading.Thread(target=wrap, args=(i, fn), daemon=True)
               for i, fn in enumerate(jobs)]
    for t in threads:
        t.start()
    deadline = time.monotonic() + max(0.0, float(budget))
    for ev in events:
        ev.wait(max(0.0, deadline - time.monotonic()))
    return results


def _first_success(jobs, budget=22, errors=None, min_wait=0):
    """并行跑多个取数任务，按 jobs 顺序（来源优先级）取第一个成功结果。

    并发保证最坏耗时约等于单个任务的超时，而不是三倍串行累加；
    按提交顺序取结果，保证质量高的来源优先，不会被先返回的备用源抢占。
    失败明细写回 errors。"""
    if not jobs:
        return None
    for item in _parallel_run(jobs, max(float(budget), float(min_wait))):
        if item is None:
            continue
        kind, val = item
        if kind == "err":
            if errors is not None:
                errors.append(type(val).__name__ + ": " + str(val)[:60])
            continue
        if val:
            return val
    return None


def web_explain(term, timeout=8, budget=22):
    """实时查一个词的网上解释：三个公开来源并发，按来源优先级采用结果。"""
    _offline_guard()
    term = clean_term(term)
    if not term:
        return _fail("没有输入要查的词")
    query = term + " 是什么意思"
    errors = []
    jobs = [lambda fn=fn: fn(query, term, timeout)
            for fn in (_from_sogou, _from_toutiao, _from_wiki)]
    r = _first_success(jobs, budget=budget, errors=errors,
                        min_wait=timeout + 2)
    if r:
        r["term"] = term      # 与收藏词条名共用同一个截断口径
        return r
    return _fail("几个网上来源暂时都没连上（" + "；".join(errors[:2]) + "）")

# ---------------------------------------------------------------- 实时热榜
def parse_baidu_hot(h, limit=12):
    """从热搜页 HTML 提取标题：支持 JSON 转义、去重、滤掉导航词。
    抽成纯函数后可在离线样本上回归，页面换了也容易修。"""
    items, seen = [], set()
    for m in re.finditer(r'"word"\s*:\s*"((?:[^"\\]|\\.)*)"', h):
        raw = m.group(1)
        try:
            title = json.loads('"' + raw + '"')
        except Exception:
            title = raw.replace('\\"', '"')
        title = _strip_tags(str(title))
        title = re.sub(r"\s+", " ", title).strip()[:200]
        if len(title) < 2 or title in seen:
            continue
        if title in NAV_WORDS or any(title.startswith(w) for w in NAV_PREFIX):
            continue
        seen.add(title)
        items.append({"title": title, "desc": "", "tag": "百度热搜",
                      "url": "https://www.baidu.com/s?wd=" + urllib.parse.quote(title)})
        if len(items) >= limit:
            break
    return items


def hot_baidu(limit=12, timeout=8):
    """百度热搜榜：此刻大家在搜什么"""
    if timeout <= 0:
        return {"ok": False, "source": "百度热搜榜", "items": [],
                "at": _stamp(), "error": "等不了这么久，先不取了"}
    h = _get("https://top.baidu.com/board?tab=realtime", UA_PC, timeout)
    items = parse_baidu_hot(h, limit)
    if not items:
        raise RuntimeError("热榜页面格式变了，暂时读不出来")
    return {"ok": True, "source": "百度热搜榜", "items": items,
            "at": _stamp(), "error": ""}

def parse_bili_hot(d, limit=10):
    """把热门 JSON 解析成条目：字段类型一律不可信，空编号回退到热门页。

    抽成纯函数后可以用离线样本回归，站点换格式时也只需改这一处。"""
    items = []
    if not isinstance(d, dict):
        return items
    data = d.get("data")
    lst = data.get("list") if isinstance(data, dict) else None
    if not isinstance(lst, list):
        return items
    for v in lst[:limit]:
        if not isinstance(v, dict):
            continue

        def field(key, default=""):
            x = v.get(key)
            return default if x is None else str(x)

        title = re.sub(r"\s+", " ", field("title")).strip()[:200]
        if not title:
            continue
        desc = re.sub(r"\s+", " ", field("desc")).strip()[:110]
        tag = field("tname", "视频")[:40] or "视频"
        bvid = field("bvid").strip()
        # 站点给的编号也不可信：只允许 BV + 字母数字，挡掉 ../、?、空格等拼路径。
        if not re.fullmatch(r"BV[0-9A-Za-z]+", bvid):
            bvid = ""
        url = ("https://www.bilibili.com/video/" + bvid if bvid
               else "https://www.bilibili.com/v/popular/all")
        items.append({"title": title, "desc": desc, "tag": tag, "url": url})
    return items


def hot_bili(limit=10, timeout=8):
    """B站热门：年轻人此刻在看什么视频"""
    if timeout <= 0:
        return {"ok": False, "source": "哔哩哔哩热门", "items": [],
                "at": _stamp(), "error": "等不了这么久，先不取了"}
    d = json.loads(_get("https://api.bilibili.com/x/web-interface/popular?ps=20&pn=1",
                        UA_PC, timeout, {"Referer": "https://www.bilibili.com"}))
    if not isinstance(d, dict) or d.get("code") != 0:
        raise RuntimeError("站点返回 code=" + str(d.get("code") if isinstance(d, dict) else "?"))
    items = parse_bili_hot(d, limit)
    if not items:
        raise RuntimeError("热门列表为空")
    return {"ok": True, "source": "哔哩哔哩热门", "items": items,
            "at": _stamp(), "error": ""}


def hot_all(timeout=8):
    """两个热榜来源并发取数，任一失败不影响另一个；顺序固定便于阅读。"""
    if timeout <= 0:
        # R336：一点等待时间都不给，就别发请求，直接说家常话。
        return {"groups": [], "errors": ["等不了这么久，先不取了"],
                "at": _stamp()}
    _offline_guard()
    out, errs = [], []

    def job(fn):
        return fn(timeout=timeout)

    for item in _parallel_run([lambda f=f: job(f) for f in (hot_baidu, hot_bili)],
                              2 * timeout + 2):
        if item is None:
            errs.append("有一个来源还没回来，先不等了")
            continue
        kind, val = item
        if kind == "err":
            errs.append(type(val).__name__ + ": " + str(val)[:60])
        elif isinstance(val, dict):
            out.append(val)
        else:
            errs.append("这个来源返回的格式不太对")
    order = {"百度热搜榜": 0, "哔哩哔哩热门": 1}
    out.sort(key=lambda r: order.get(r.get("source", ""), 9))
    return {"groups": out, "errors": errs, "at": _stamp()}

# ---------------------------------------------------------------- 网络与词库
def check_network(timeout=6):
    if timeout <= 0:
        return False, "等不了这么久，先不试了；本机词库照样能查。"
    _offline_guard()
    t0 = time.monotonic()
    targets = [
        ("https://api.bilibili.com/x/web-interface/popular?ps=1&pn=1",
         {"Referer": "https://www.bilibili.com"}),
        ("https://top.baidu.com/board?tab=realtime", None),
    ]

    def probe(item):
        u, hdr = item
        _get(u, UA_PC, timeout, hdr, max_bytes=4096)
        return True

    for item in _parallel_run([lambda x=x: probe(x) for x in targets],
                              timeout + 2):
        if item and item[0] == "ok" and item[1] is True:
            return True, "网络通畅（用时 %.1f 秒）" % (time.monotonic() - t0)
    return False, "暂时连不上网，本机词库照样能查；过一会儿再试就好。"


MAX_WORDBANK = 200          # 单次在线更新最多收多少条
MAX_WORDBANK_SCAN = 2000   # 最多检查多少条，防止全无效文件把窗口拖住
MAX_WORDBANK_FIELD = 600    # 每个字段最多保留多少字


def fetch_wordbank(url, timeout=10):
    """从用户填写的网址下载词库 JSON，返回「消毒后」的词条列表。

    网上文件不可信：字段可能是字典/数字/超长文本，条数可能上万；
    这里统一转字符串、限长、限条数，避免撑爆本机小本本或渲染卡死。"""
    if timeout <= 0:
        return []
    _offline_guard()
    u = safe_http_url(url)
    if not u:
        raise ValueError("请填写以 http:// 或 https:// 开头的完整网址")
    raw = _get(u, UA_PC, timeout)
    d = json.loads(raw)
    entries = d.get("entries") if isinstance(d, dict) else d
    if not isinstance(entries, list):
        raise ValueError("文件格式不对：需要一个词条列表")
    cleaned = []
    # 网上文件不可信：成千上万条全无效也要有扫描上限，
    # 不能让一句「格式不对」把整个窗口卡住。
    for e in entries[:MAX_WORDBANK_SCAN]:
        if not isinstance(e, dict):
            continue
        term = clean_term(e.get("term"), 40, lower=False)
        plain = clean_term(e.get("plain"), MAX_WORDBANK_FIELD, lower=False)
        if not term or not plain:
            continue
        item = {"term": term, "plain": plain}
        for k in ("cat", "level", "why", "analogy", "example",
                  "reply", "attitude", "read", "source"):
            v = e.get(k)
            if v is not None:
                item[k] = clean_term(v, MAX_WORDBANK_FIELD, lower=False)
        al = e.get("aliases")
        item["aliases"] = ([x for x in (clean_term(a, 40, lower=False) for a in al
                                        if isinstance(a, (str, int, float))) if x][:12]
                           if isinstance(al, list) else [])
        cleaned.append(item)
        if len(cleaned) >= MAX_WORDBANK:
            break
    if not cleaned:
        raise ValueError("文件里没有找到可用的词条")
    return cleaned
