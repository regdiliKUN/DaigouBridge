# -*- coding: utf-8 -*-
"""圆角视觉组件（R221–R225）：卡片、按钮、界面内提示条。

Tk 原生控件都是方角；这里用 Canvas 自绘圆角，同时保持
「pack / cget / configure / winfo_class」与原来一致，页面代码不用改。
"""
import sys
import tkinter as tk


def round_rect(cv, x0, y0, x1, y1, r, **kw):
    """用平滑多边形画圆角矩形；Tk 8.6 没有 create_round_rect。"""
    r = max(0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
           x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return cv.create_polygon(pts, smooth=True, **kw)


def _bg_of(widget, fallback):
    try:
        return str(widget.cget("bg"))
    except Exception:
        return fallback


def _darken(color, factor=0.86):
    try:
        h = color.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return "#%02X%02X%02X" % tuple(min(255, int(c * factor))
                                       for c in (r, g, b))
    except Exception:
        return color


def _theme(key, fallback):
    A = sys.modules.get("app")
    return getattr(A, key, fallback) if A else fallback


# ---------------------------------------------------------------- 圆角卡片
class RoundedCard(tk.Frame):
    """外层画圆角（带一圈淡描边），返回 inner 给页面继续 pack 子控件。"""

    def __init__(self, parent, bg, border, outer_bg, radius=14,
                 padx=20, pady=16):
        tk.Frame.__init__(self, parent, bg=outer_bg)
        self.pack(fill="x", padx=24, pady=9)
        self._bg, self._border = bg, border
        self._radius, self._padx, self._pady = radius, padx, pady
        self._last = None
        self.cv = tk.Canvas(self, bg=outer_bg, highlightthickness=0,
                            bd=0, height=40)
        self.cv.pack(fill="x")
        self.inner = tk.Frame(self.cv, bg=bg)
        self.win = self.cv.create_window((padx, pady), window=self.inner,
                                         anchor="nw")
        self.bind("<Configure>", self._redraw)
        self.inner.bind("<Configure>", lambda e: self._redraw())
        self._idle = self.after_idle(self._redraw)
        self.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event=None):
        try:
            self.after_cancel(self._idle)
        except Exception:
            pass

    def _redraw(self, event=None):
        try:
            self.inner.update_idletasks()
            w = max(140, self.winfo_width())
            h = max(40, self.inner.winfo_reqheight() + 2 * self._pady)
            key = (w, h)
            if key == self._last:
                return
            self._last = key
            self.cv.configure(height=h)
            self.cv.delete("shape")
            round_rect(self.cv, 1, 1, w - 2, h - 2, self._radius,
                       fill=self._bg, outline=self._border, width=1,
                       tags="shape")
            self.cv.tag_lower("shape")
            self.cv.itemconfig(self.win,
                               width=max(60, w - 2 * self._padx - 4))
        except Exception:
            pass


# ---------------------------------------------------------------- 圆角按钮
class RoundButton(tk.Canvas):
    """自绘圆角按钮；对外保持 tk.Button 的常用接口，避免牵动 200+ 个调用点。"""

    _MAP = ("text", "bg", "fg", "font", "command", "padx", "pady",
            "activebackground", "activeforeground", "relief", "bd", "cursor")

    def __init__(self, parent, text="", command=None, bg="#C0662F",
                 fg="#FFFFFF", font=None, padx=18, pady=9, radius=12,
                 activebackground=None, activeforeground=None,
                 relief="flat", bd=0, cursor="hand2", **kw):
        tk.Canvas.__init__(self, parent, bg=_bg_of(parent, "#F6F1E7"),
                           highlightthickness=0, bd=0, cursor=cursor)
        self._text, self._bg, self._fg = str(text), bg, fg
        self._active_fg = activeforeground or fg
        self._font, self._cmd = font, command
        self._padx, self._pady, self._radius = padx, pady, radius
        self._hover_bg = activebackground or _darken(bg)
        self._hover = False
        self._cursor = cursor
        self._pressed = False
        self._state = "normal"
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._guarded_release)
        # R251：Canvas 默认不收焦点，Tab 会跳过所有自绘按钮。
        self.configure(takefocus=1)
        self._focused = False
        self.bind("<Key-space>", self._key_activate)
        self.bind("<Key-Return>", self._key_activate)
        self.bind("<FocusIn>", self._focus_in)
        self.bind("<FocusOut>", self._focus_out)
        self.bind("<Destroy>", self._on_destroy)
        self._draw()

    def _on_destroy(self, e=None):
        """R275：撤掉键盘按下的延时回调，控件销毁后不留 Tcl 噪音。"""
        try:
            t = getattr(self, "_release_timer", None)
            if t is not None:
                self.after_cancel(t)
        except Exception:
            pass

    def winfo_class(self):
        # 冒烟 / 自检按 "Button" 找按钮，保持识别口径不变。
        return "Button"

    def cget(self, key):
        key = str(key).lstrip("-")
        font_name = (self._font.name if hasattr(self._font, "name")
                     else self._font)
        vals = {"text": self._text, "bg": self._bg, "fg": self._fg,
                "font": font_name, "command": self._cmd,
                "padx": self._padx, "pady": self._pady,
                "activebackground": self._hover_bg,
                "activeforeground": self._active_fg, "relief": "flat",
                "bd": 0,
                "cursor": ("arrow" if self._state == "disabled"
                           else self._cursor),
                "state": self._state}
        if key in vals:
            return vals[key]
        try:
            got = tk.Canvas.cget(self, key)
        except tk.TclError:
            return None            # R334：与 configure 静默接受未知项对称
        if key in ("width", "height"):
            try:
                return int(got)
            except Exception:
                return 0
        return got

    def configure(self, *args, **kw):
        if args and not kw:
            if len(args) == 1:
                return self.cget(args[0])
            key = str(args[0]).lstrip("-")
            return self.configure(**{key: args[1]})
        changed = False
        # R333：先统一去掉前导横线，再走原有分支，避免重复 pop 同一个键。
        kw = {str(k).lstrip("-"): v for k, v in kw.items()}
        for key, val in list(kw.items()):
            if key == "text":
                self._text = str(val); changed = True; kw.pop(key)
            elif key == "fg":
                self._fg = val; changed = True; kw.pop(key)
            elif key == "bg":
                if self._hover_bg == _darken(self._bg):
                    self._hover_bg = _darken(val)
                self._bg = val; changed = True; kw.pop(key)
            elif key == "font":
                self._font = val; changed = True; kw.pop(key)
            elif key == "state":
                self._state = val; changed = True; kw.pop(key)
                try:
                    tk.Canvas.configure(
                        self, state=val,
                        cursor=("arrow" if val == "disabled"
                                else self._cursor))
                except Exception:
                    pass
            elif key == "command":
                self._cmd = val; changed = True; kw.pop(key)
            elif key in ("activebackground", "activeforeground",
                         "relief", "bd", "padx", "pady", "cursor"):
                if key == "activebackground":
                    self._hover_bg = val
                elif key == "activeforeground":
                    self._active_fg = val
                elif key == "cursor":
                    self._cursor = val
                kw.pop(key)
        if kw:
            try:
                tk.Canvas.configure(self, **kw)
            except tk.TclError:
                # R314：一个笔误的配置名不该让整页崩掉；逐个重试，
                # 保留合法项、丢弃未知项。
                for key in list(kw):
                    try:
                        tk.Canvas.configure(self, **{key: kw[key]})
                    except tk.TclError:
                        pass
        if changed:
            self._draw()

    # Tk 允许 config 作为 configure 的别名
    config = configure

    def _size(self):
        try:
            f = self._font
            if isinstance(f, str):
                import tkinter.font as _tkfont
                f = _tkfont.Font(font=f)
            w = f.measure(self._text) + 2 * self._padx
            h = f.metrics("linespace") + 2 * self._pady
        except Exception:
            w, h = len(self._text) * 14 + 2 * self._padx, 34
        return max(48, int(w)), max(28, int(h))

    def _draw(self):
        self.delete("all")
        w, h = self._size()
        self.configure(width=w, height=h)
        fill = (_darken(self._hover_bg) if self._pressed else
                (self._hover_bg if self._hover else self._bg))
        if self._state == "disabled":
            fill = _theme("SUBTLE", "#E8DBC4")
        round_rect(self, 1, 1, w - 1, h - 1, self._radius,
                   fill=fill, outline=fill, width=1)
        self.create_text(w // 2, h // 2, text=self._text,
                         fill=(self._active_fg if self._hover else self._fg),
                         font=self._font)
        try:
            if self._focused:
                round_rect(self, 2, 2, w - 2, h - 2, self._radius,
                           fill="", outline=_theme("ACCENT", "#C0662F"),
                           width=2)
        except Exception:
            pass

    def _key_activate(self, e):
        """空格 / 回车等价于鼠标点击（R251 / R275 去重）。"""
        if self._state == "disabled":
            return
        self._pressed = True
        self._draw()
        try:
            self._release_timer = self.after(
                90, lambda: (setattr(self, "_pressed", False), self._draw()))
        except Exception:
            pass
        self._release(e)

    def _focus_in(self, e):
        self._focused = True
        self._draw()

    def _focus_out(self, e):
        self._focused = False
        self._draw()

    def _guarded_release(self, e):
        self._pressed = False
        self._draw()
        if self._state == "disabled":
            return
        self._release(e)

    def _enter(self, e):
        if self._state == "disabled":
            return
        self._hover = True
        self._draw()

    def _leave(self, e):
        self._hover = False
        self._draw()

    def _press(self, e):
        if self._state == "disabled":
            return
        self._pressed = True
        self._draw()

    def invoke(self):
        """与 tk.Button.invoke() 对齐：程序化触发一次点击（R258）。"""
        if self._state == "disabled":
            return ""
        self._release(None)
        return ""

    def _release(self, e):
        if self._cmd:
            try:
                self._cmd()
            except Exception:
                try:
                    import traceback as _tb
                    _mod = sys.modules.get("app")
                    _a = _mod._APP_REF[0] if _mod else None
                    if _a is not None:
                        _a._log(_tb.format_exc())
                except Exception:
                    pass


# ---------------------------------------------------------------- 内嵌提示条
def notice_text(title, msg):
    """收成一行；超长时尽量在句号处断，别把话拦腰切（R270）。"""
    raw = "%s  %s" % (str(title), str(msg))
    def _hidden(c):
        o = ord(c)
        return (o < 32 or o == 127 or 0x80 <= o <= 0x9F
                or 0x200B <= o <= 0x200F or 0x202A <= o <= 0x202E
                or 0x2060 <= o <= 0x206F or o in (0xFEFF, 0x00AD)
                or o in (0x180E, 0x061C, 0x115F, 0x1160,
                         0x2800, 0x3164, 0xFFA0))
    layout_spaces = (chr(0x3000), chr(0x00A0), chr(0x202F), chr(0x205F))
    text = "".join((" " if _hidden(c) or c in layout_spaces else c)
                   for c in raw)
    if len(text) > 90:
        cut = text[:88]
        for sep in ("。", "；", "，", " "):
            p = cut.rfind(sep)
            if p >= 60:
                cut = cut[:p + 1]
                break
        tail = cut.rstrip("， ,")
        text = (tail if tail.endswith(("。", "！", "？", "；"))
                else tail + "…")
    return text


def show_notice(app, title, msg, kind="info"):
    """在窗口顶部浮一条圆角提示，不弹任何系统对话框 / 外部窗口。"""
    try:
        root = app.root
        if not root.winfo_exists():
            return
        old = getattr(app, "_notice", None)
        if old is not None and old.winfo_exists():
            old.destroy()
    except Exception:
        return
    bg = _theme("WARN_BG", "#FBF1DF")
    ink = _theme("WARN_INK", "#7A5326")
    text = notice_text(title, msg)
    try:
        avail = max(120, root.winfo_width() - 40)
        width = min(564, avail)
        holder = tk.Frame(root, bg=_theme("BG", "#F6F1E7"))
        cv = tk.Canvas(holder, bg=_theme("BG", "#F6F1E7"),
                       highlightthickness=0, bd=0, height=52)
        cv.pack(fill="x")
        round_rect(cv, 2, 2, width - 4, 50, 14, fill=bg,
                   outline=_theme("LINE", "#E4D9C6"), width=1)
        cv.create_text(18, 26, text=text, anchor="w", fill=ink,
                       font=("Microsoft YaHei", 11), width=width - 44)
        holder.place(relx=0.5, rely=0.015, anchor="n", width=width, height=54)
        app._notice = holder
        holder._timer = holder.after(3800, lambda: _close(app, holder))
        holder.bind("<Destroy>", lambda e: _cancel_timer(holder))
    except Exception:
        pass


def _cancel_timer(holder):
    """浮层一旦销毁就撤掉自己的定时回调（R256）。"""
    try:
        t = getattr(holder, "_timer", None)
        if t is not None:
            holder.after_cancel(t)
    except Exception:
        pass


def _close(app, holder):
    try:
        if holder.winfo_exists():
            holder.destroy()
        if getattr(app, "_notice", None) is holder:
            app._notice = None
    except Exception:
        pass
