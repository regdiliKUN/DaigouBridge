# -*- coding: utf-8 -*-
"""界面冒烟测试：逐个打开每个页面，抓出运行时异常（构建期使用）"""
import os
import sys
import time
import tkinter as tk
import app as A
import net_tools as N

# 界面冒烟绝不能真去联网：用本地假数据替掉 hot_all / web_explain 两个入口，
# 保证每个页面场景都能离线、稳定、可复现地跑完。
N.hot_all = lambda timeout=8: {
    "groups": [{"source": "测试热榜", "items": [
        {"title": "电子榨菜", "tag": "热",
         "url": "https://www.baidu.com/s?wd=test"}]}],
    "errors": [], "at": "冒烟测试"}
N.web_explain = lambda term, timeout=8, budget=22: {
    "ok": False, "error": "冒烟测试不联网"}

logs = []
A.App._log = lambda self, msg: logs.append(msg)

root = tk.Tk()
root.withdraw()   # R224：冒烟不许弹出可见窗口
root.geometry("1200x820")
a = A.App(root)

# 冒烟里点非法链接会弹提示框，测试环境不能真弹窗阻塞
A.messagebox.showwarning = lambda *a, **k: None
A.messagebox.showinfo = lambda *a, **k: None
# 冒烟绝不能真打开浏览器 / 资源管理器：会把不存在的 file:// 页面弹到用户桌面。
A.webbrowser.open = lambda u, *a, **k: True
A.os.startfile = lambda d: None


def check_theme(a, name):
    """冒烟里真的验控件底色，不再只调 set_theme 就算过（R192）。"""
    want = A.THEMES[name]
    got = str(a.content.winfo_children()[0].cget("bg"))
    root_bg = str(a.root.cget("bg"))
    if got.lower() != want["BG"].lower() or root_bg.lower() != want["BG"].lower():
        raise AssertionError("切到%s后控件没真的变色：%s / %s" % (name, got, root_bg))

    def kids(w):
        for k in w.winfo_children():
            yield k
            for x in kids(k):
                yield x
    if not any(w.winfo_class() == "Canvas" for w in kids(a.content)):
        raise AssertionError("页面里没有圆角自绘画布")
    all_kids = list(kids(a.root))
    btns = [w for w in all_kids if w.winfo_class() == "Button"]
    if not any(str(w.cget("fg")).lower() == want["BTN_INK"].lower()
               for w in btns):
        raise AssertionError("切到%s后按钮文字没用 BTN_INK" % name)
    ents = [w for w in all_kids if isinstance(w, tk.Entry)]
    if ents and any(str(w.cget("selectbackground")).lower()
                    != want["SEL_BG"].lower() for w in ents):
        raise AssertionError("切到%s后输入框选中态没跟着换" % name)
    return True


def step_bad_settings():
    old = a.settings
    a.settings = A.sanitize_settings(
        {"scale": "abc", "online": "yes", "speak": None, "wordbank_url": 123})
    a.show(a.page_settings)
    a.settings = old


def step_empty_kb():
    old_kb, old_all = a.kb, a.all_entries
    a.kb = {"meta": {}, "categories": [], "entries": []}
    a.all_entries = []
    a._build_index()
    a.show(a.page_all)
    a.kb, a.all_entries = old_kb, old_all
    a._build_index()


import ui_rounded as U   # R356：新能力场景要用组件工厂


def _smoke_dash_option():
    b = U.RoundButton(root, text="甲", font=("Microsoft YaHei", 12))
    b.configure(**{"-text": "乙"})
    assert str(b.cget("text")) == "乙"
    b.destroy()


def _smoke_hidden_chars():
    for cp in (0x200B, 0x180E, 0x061C, 0x2800, 0x3000, 0x00A0):
        assert chr(cp) not in U.notice_text("提示", "你好" + chr(cp) + "世界")


def _smoke_inf_page():
    assert A.clamp_page(float("inf"), 100) == A.clamp_page(10 ** 9, 100)


def _smoke_unknown_key():
    b = U.RoundButton(root, text="甲", font=("Microsoft YaHei", 12))
    b.configure(nonexistent_option=1)
    assert b.cget("nonexistent_option") is None
    b.destroy()


def _smoke_long_notice():
    t = U.notice_text("提示", "先把第一步做完了。然后再接着做第二步，慢慢来不用着急。" * 5)
    assert len(t) <= 90 and t.endswith(("。", "！", "？", "；", "…"))


steps = [
    ("首页", lambda: a.show(a.page_home)),
    ("搜索-离线", lambda: a.show(a.page_search, "电子榨菜", False)),
    ("搜索-本地无结果", lambda: a.show(a.page_search, "不存在的词xyz", False)),
    ("词条详情", lambda: a.show(a.page_detail, a.kb["entries"][0])),
    ("词条详情-完整", lambda: a.show(a.page_detail, a.kb["entries"][3], (a.page_home, ()))),
    ("一句话翻译", lambda: a.show(a.page_translate)),
    ("翻译-执行", lambda: a._do_translate("今天 emo 了，找个饭搭子，边吃边刷电子榨菜，这剧 yyds")),
    ("热榜-离线", lambda: a.show(a.page_hot)),
    ("分类页", lambda: a.show(a.page_category, "防骗提醒")),
    ("全部词条", lambda: a.show(a.page_all)),
    ("设置页", lambda: a.show(a.page_settings)),
    ("特大字号", lambda: (a._set_scale(2), a.show(a.page_home))),
    ("标准字号", lambda: (a._set_scale(0), a.show(a.page_settings))),
    ("联网开关", lambda: (a._set_online(True), a.show(a.page_hot))),
    ("热榜-原文链接", lambda: (
        a._set_online(True),
        setattr(a, "hot_cache", (time.time(), {
            "at": "冒烟测试",
            "groups": [{"source": "测试来源", "items": [
                {"title": "电子榨菜", "tag": "热", "url": "https://www.baidu.com/s?wd=test"},
                {"title": "非法协议应被拦下", "tag": "热", "url": "ftp://bad.example/x"},
            ]}],
        })),
        a.show(a.page_hot))),
    ("错字近似提示", lambda: a.show(a.page_search, "电子榨莱", False)),
    ("长句翻译", lambda: (a.show(a.page_translate),
                          a._do_translate("今天 emo 了，找个饭搭子，" * 12))),
    ("损坏设置净化", step_bad_settings),
    ("空词库合并", step_empty_kb),
    ("超长输入翻译", lambda: (a.show(a.page_translate),
                              a._do_translate("哈基米 " * 300))),
    ("非法链接点击", lambda: a._open_link("ftp://bad.example/x")),
    ("非法字号档位", lambda: (A.sanitize_settings({"scale": 99}),
                              a.show(a.page_settings))),
    ("本机词条详情-无死按钮", lambda: a.show(a.page_detail, a.kb["entries"][0])),
    ("热榜脏标题", lambda: (
        a._set_online(True),
        setattr(a, "hot_cache", (time.time(), {
            "at": "冒烟", "groups": [{"source": "脏数据", "items": [
                {"title": "正常\u202e标题" + "啊" * 3000,
                 "tag": 123, "url": "ftp://bad.example/x"}]}]})),
        a.show(a.page_hot))),
    ("脏分类词条行", lambda: a._entry_row(
        tk.Frame(a.content),
        {"term": "x", "plain": "y", "cat": 123, "aliases": [], "level": "常见"})),
    ("字号越界", lambda: (a._set_scale(99), a.show(a.page_home))),
    ("离线闸门", lambda: (a._set_online(False),
                          a._load_hot(tk.Frame(a.content), force=True))),
    ("网上错误家常话", lambda: a._web_result(
        tk.Frame(a.content), {"ok": False, "error": "URLError: timed out"}, "x")),
    ("NFC 组合字符检索", lambda: a.search_local("cafe\u0301")),
    ("组合字符翻译", lambda: (a.show(a.page_translate),
                              a._do_translate("今天 cafe\u0301 真不错"))),
    ("热榜条数上限", lambda: (
        a._set_online(True),
        setattr(a, "hot_cache", (time.time(), {
            "at": "冒烟", "groups": [{"source": "脏数据", "items": [
                {"title": "热搜%d" % i, "tag": "热", "url": ""}
                for i in range(200)]}]})),
        a.show(a.page_hot))),
    ("热榜错误家常话", lambda: a._render_hot(
        tk.Frame(a.content), {"groups": [], "at": "刚刚",
                              "errors": ["URLError: timed out"]})),
    ("单实例锁重复调用", lambda: A.single_instance_lock()),
    ("目录打开失败", lambda: a._open_dir(
        os.path.join(os.path.dirname(__file__), "不存在的目录"))),
    ("切到夜里模式", lambda: (a.set_theme("dark"), check_theme(a, "dark"))),
    ("切回白天模式", lambda: (a.set_theme("light"), check_theme(a, "light"))),
    ("前导横线选项归一", lambda: _smoke_dash_option()),
    ("不可见控制符清洗", lambda: _smoke_hidden_chars()),
    ("无穷页码钳到末页", lambda: _smoke_inf_page()),
    ("未知配置读写对称", lambda: _smoke_unknown_key()),
    ("长文案句号收口", lambda: _smoke_long_notice()),
]

for name, fn in steps:
    before = len(logs)
    try:
        fn()
        for _ in range(3):
            root.update()
        new = logs[before:]
        print(("[FAIL] " if new else "[ OK ] ") + name + (("  << " + new[0][:200]) if new else ""))
    except Exception as e:
        print("[FAIL] %s << %s: %s" % (name, type(e).__name__, e))
        import traceback
        traceback.print_exc()

a._set_online(False)
root.destroy()
print("\n--- 日志条数:", len(logs), "---")
if logs:
    print(logs[0][:1500])
sys.exit(1 if logs else 0)
