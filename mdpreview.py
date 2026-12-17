"""Markdown preview for PyEditor.

View > Markdown Preview (Ctrl+Shift+V, or F5 in a .md file) shows the formatted page beside
the editor and updates as you type. "Open in Browser" shows the same page in your web browser
through PyEditor's live preview server, reloading every time you save (browsers also work
with screen readers).

Supported: headings (# and underlined), paragraphs, **bold**, *italic*, ~~strike~~, `code`,
fenced and indented code blocks, > quotes, - / * / + / 1. lists (nested), - [ ] checkboxes,
tables, --- lines, [links](url), <https://autolinks>, bare https:// links and ![images](file).

Safety:
- raw HTML in the file is shown as text, never run, in PyEditor and in the browser
- links only go to web pages (http/https), email (mailto), headings on the page (#...) or
  files next to this one; javascript:, data:, file: and other links are dropped
- the browser page carries a Content-Security-Policy that only allows PyEditor's own reload
  script, so even a mistake in this file couldn't run code from the Markdown
- in PyEditor, only local PNG/GIF images up to 10 MB are drawn; web images are shown as a
  note (nothing is downloaded)
"""
import html
import os
import re
import tkinter as tk
import urllib.parse
import webbrowser
from tkinter import font as tkfont
from tkinter import ttk

# ------------------------------------------------------------------ parsing
FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})\s*([\w+#.-]*)[^`]*$")
ATX = re.compile(r"^ {0,3}(#{1,6})(?:\s+(.*?))?(?:\s+#+)?\s*$")
HR = re.compile(r"^ {0,3}([-*_])(?:\s*\1){2,}\s*$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)\s*$")
BULLET = re.compile(r"^( *)([-*+])\s+(.*)$")
ORDERED = re.compile(r"^( *)(\d{1,9})[.)]\s+(.*)$")
TASK = re.compile(r"^\[([ xX])\]\s+(.*)$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{1,}:?\s*(\|\s*:?-{1,}:?\s*)*\|?\s*$")


def _split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    cells, cur, i = [], "", 0
    while i < len(line):
        if line[i] == "\\" and i + 1 < len(line) and line[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if line[i] == "|":
            cells.append(cur.strip())
            cur = ""
        else:
            cur += line[i]
        i += 1
    cells.append(cur.strip())
    return cells


def parse_blocks(src, first_line=1):
    """Markdown text -> a list of blocks. Each block is a dict with "type" and "line"
    (the line number in the file where it starts)."""
    lines = src.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").split("\n")
    blocks, i, n = [], 0, len(lines)

    def starts_block(j):
        s = lines[j]
        return (not s.strip() or ATX.match(s) or FENCE.match(s) or HR.match(s)
                or s.lstrip().startswith(">") or BULLET.match(s) or ORDERED.match(s))

    while i < n:
        line, ln = lines[i], first_line + i
        if not line.strip():
            i += 1
            continue
        m = FENCE.match(line)
        if m:
            fence, lang, body = m.group(2), m.group(3), []
            i += 1
            while i < n and not re.match(r"^ {0,3}" + re.escape(fence[0]) + "{%d,}\\s*$"
                                         % len(fence), lines[i]):
                body.append(lines[i])
                i += 1
            i += 1
            blocks.append({"type": "code", "lang": lang, "text": "\n".join(body), "line": ln})
            continue
        m = ATX.match(line)
        if m:
            blocks.append({"type": "heading", "level": len(m.group(1)),
                           "text": (m.group(2) or "").strip(), "line": ln})
            i += 1
            continue
        if HR.match(line):
            blocks.append({"type": "hr", "line": ln})
            i += 1
            continue
        if line.startswith("    "):
            body = []
            while i < n and (lines[i].startswith("    ") or not lines[i].strip()):
                body.append(lines[i][4:])
                i += 1
            while body and not body[-1].strip():
                body.pop()
            blocks.append({"type": "code", "lang": "", "text": "\n".join(body), "line": ln})
            continue
        if line.lstrip().startswith(">"):
            body = []
            while i < n and lines[i].strip() and (lines[i].lstrip().startswith(">") or body):
                s = lines[i].lstrip()
                if s.startswith(">"):
                    s = s[1:]
                    s = s[1:] if s.startswith(" ") else s
                elif starts_block(i):
                    break
                body.append(s)
                i += 1
            blocks.append({"type": "quote", "line": ln,
                           "blocks": parse_blocks("\n".join(body), ln)})
            continue
        if BULLET.match(line) or ORDERED.match(line):
            blk, i = _parse_list(lines, i, first_line)
            blocks.append(blk)
            continue
        if "|" in line and i + 1 < n and TABLE_SEP.match(lines[i + 1]) and "-" in lines[i + 1]:
            head = _split_row(line)
            aligns = []
            for c in _split_row(lines[i + 1]):
                c = c.strip()
                aligns.append("center" if c.startswith(":") and c.endswith(":") else
                              "right" if c.endswith(":") else "left")
            rows = []
            i += 2
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append({"type": "table", "head": head, "aligns": aligns, "rows": rows,
                           "line": ln})
            continue
        # a paragraph: runs until a blank line or another kind of block
        para = [line]
        i += 1
        while i < n and lines[i].strip():
            s = SETEXT.match(lines[i])
            if s:
                blocks.append({"type": "heading", "level": 1 if s.group(1)[0] == "=" else 2,
                               "text": " ".join(p.strip() for p in para), "line": ln})
                para = None
                i += 1
                break
            if starts_block(i):
                break
            para.append(lines[i])
            i += 1
        if para is not None:
            blocks.append({"type": "para", "text": "\n".join(p.strip() for p in para)
                           if not any(p.endswith("  ") for p in para) else
                           "\n".join(p.lstrip() for p in para), "line": ln})
    return blocks


def _parse_list(lines, i, first_line):
    m = BULLET.match(lines[i]) or ORDERED.match(lines[i])
    ordered = bool(ORDERED.match(lines[i])) and not BULLET.match(lines[i])
    indent = len(m.group(1))
    start = int(m.group(2)) if ordered else 1
    items, n = [], len(lines)
    blk = {"type": "list", "ordered": ordered, "start": start, "items": items,
           "line": first_line + i}
    while i < n:
        m = (ORDERED if ordered else BULLET).match(lines[i])
        if not m or len(m.group(1)) != indent:
            break
        content_indent = len(lines[i]) - len(m.group(3)) if m.group(3) else indent + 2
        body, item_line = [m.group(3)], first_line + i
        i += 1
        while i < n:
            s = lines[i]
            if not s.strip():
                # a blank line continues the item only if indented text follows
                if i + 1 < n and lines[i + 1].strip() and (
                        len(lines[i + 1]) - len(lines[i + 1].lstrip()) >= content_indent):
                    body.append("")
                    i += 1
                    continue
                break
            lead = len(s) - len(s.lstrip())
            if lead <= indent and (BULLET.match(s) or ORDERED.match(s)):
                break
            if lead < content_indent and (ATX.match(s) or HR.match(s) or FENCE.match(s)
                                          or s.lstrip().startswith(">")):
                break
            body.append(s[min(lead, content_indent):] if lead >= content_indent
                        or BULLET.match(s) or ORDERED.match(s) else s.lstrip())
            i += 1
        check = None
        t = TASK.match(body[0])
        if t:
            check = t.group(1) != " "
            body[0] = t.group(2)
        items.append({"check": check, "line": item_line,
                      "blocks": parse_blocks("\n".join(body), item_line)})
    return blk, i


# inline: (text, styles, link) spans. styles: subset of {"b", "i", "s", "code"}
INLINE = re.compile(
    r"(?P<esc>\\[\\`*_{}\[\]()#+\-.!|~<>])"
    r"|(?P<code>(?P<ticks>`+)(?P<codetext>.+?)(?P=ticks))"
    r"|(?P<img>!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]*)(?:\s+\"[^\"]*\")?\))"
    r"|(?P<link>\[(?P<ltext>(?:[^\[\]]|\[[^\]]*\])*)\]\((?P<href>[^)\s]*)(?:\s+\"[^\"]*\")?\))"
    r"|(?P<auto><(?P<aurl>(?:https?://|mailto:)[^>\s]+)>)"
    r"|(?P<bare>https?://[^\s<>()]*[^\s<>().,;:!?'\"])"
    r"|(?P<strong>\*\*(?=\S)(?P<st>.+?)(?<=\S)\*\*|__(?=\S)(?P<st2>.+?)(?<=\S)__(?!\w))"
    r"|(?P<em>\*(?=[^\s*])(?P<em1>.+?)(?<=[^\s*])\*|(?<!\w)_(?=\S)(?P<em2>.+?)(?<=\S)_(?!\w))"
    r"|(?P<strike>~~(?=\S)(?P<sk>.+?)(?<=\S)~~)"
    r"|(?P<br>(?: {2,}|\\)\n)"
    r"|(?P<nl>\n)", re.S)


def parse_inline(text, styles=frozenset(), link=None):
    out, pos = [], 0

    def add(t, st=styles, ln=link):
        if not t:
            return
        if out and out[-1][1] == st and out[-1][2] == ln and not out[-1][3]:
            out[-1] = (out[-1][0] + t, st, ln, None)
        else:
            out.append((t, st, ln, None))

    for m in INLINE.finditer(text):
        add(text[pos:m.start()])
        pos = m.end()
        k = m.lastgroup
        if m.group("esc"):
            add(m.group("esc")[1])
        elif m.group("code"):
            add(m.group("codetext").strip(" ") or m.group("codetext"), styles | {"code"})
        elif m.group("img"):
            out.append((m.group("alt"), styles, link, m.group("src")))
        elif m.group("link"):
            out.extend(parse_inline(m.group("ltext"), styles, m.group("href")))
        elif m.group("auto"):
            add(m.group("aurl"), styles, m.group("aurl"))
        elif m.group("bare"):
            add(m.group("bare"), styles, link or m.group("bare"))
        elif m.group("strong"):
            out.extend(parse_inline(m.group("st") or m.group("st2"), styles | {"b"}, link))
        elif m.group("em"):
            out.extend(parse_inline(m.group("em1") or m.group("em2"), styles | {"i"}, link))
        elif m.group("strike"):
            out.extend(parse_inline(m.group("sk"), styles | {"s"}, link))
        elif m.group("br"):
            add("\n")
        elif k == "nl" or m.group("nl"):
            add(" ")
    add(text[pos:])
    return out


def plain_text(text):
    return "".join(t for t, _s, _l, img in parse_inline(text) if not img)


def slug(text):
    """The #anchor for a heading, the same way GitHub makes them."""
    s = re.sub(r"[^\w\- ]", "", plain_text(text).strip().lower())
    return s.replace(" ", "-")


SAFE_SCHEMES = ("http", "https", "mailto")


def safe_url(url, image=False):
    """The link if it's safe to follow, else None. Allowed: http(s), mailto (not for
    images), #anchors and relative paths. Never javascript:, data:, file:, vbscript:..."""
    url = (url or "").strip()
    if not url:
        return None
    # browsers ignore control characters and spaces inside a scheme ("java\tscript:")
    probe = re.sub(r"[\x00-\x20\x7f]", "", url)
    scheme = urllib.parse.urlsplit(probe).scheme.lower()
    if scheme:
        if scheme in (("http", "https") if image else SAFE_SCHEMES) and len(scheme) > 1:
            return url
        return None
    if probe.startswith("//"):          # //host/page: a web link without https:
        return None if image else "https:" + probe
    if probe.startswith("\\"):         # \\server\share: a Windows network path
        return None
    return url


# ------------------------------------------------------------------ HTML (for the browser)
PAGE_CSS = """
:root { color-scheme: light dark; }
body { font: 16px/1.6 system-ui, -apple-system, "Segoe UI", Ubuntu, sans-serif;
       max-width: 860px; margin: 2rem auto; padding: 0 1.25rem; color: #1f2328; background: #fff; }
a { color: #0550ae; }
code, pre { font-family: ui-monospace, "DejaVu Sans Mono", Menlo, Consolas, monospace; }
code { background: #eff1f3; padding: .1em .35em; border-radius: 4px; font-size: 90%; }
pre { background: #f6f8fa; padding: 1rem; overflow: auto; border-radius: 6px; }
pre code { background: none; padding: 0; font-size: 90%; }
blockquote { margin: 0; padding: 0 1em; color: #4a4f57; border-left: .25em solid #d0d7de; }
table { border-collapse: collapse; } th, td { border: 1px solid #d0d7de; padding: .35em .8em; }
h1, h2 { border-bottom: 1px solid #d8dee4; padding-bottom: .3em; }
img { max-width: 100%; } hr { border: 0; border-top: 2px solid #d8dee4; }
li.task { list-style: none; } .box { font-family: ui-monospace, monospace; margin-right: .4em; }
@media (prefers-color-scheme: dark) {
  body { color: #e6edf3; background: #0d1117; } a { color: #79c0ff; }
  code { background: #262c36; } pre { background: #161b22; }
  blockquote { color: #a8b1bb; border-color: #3d444d; } th, td { border-color: #3d444d; }
  h1, h2, hr { border-color: #3d444d; }
}
"""


def _inline_html(text):
    out = []
    for t, styles, link, img in parse_inline(text):
        if img is not None:
            src = safe_url(img, image=True)
            out.append(f'<img src="{html.escape(src)}" alt="{html.escape(t)}">' if src
                       else html.escape(f"[image: {t}]"))
            continue
        piece = html.escape(t).replace("\n", "<br>\n")
        if "code" in styles:
            piece = f"<code>{piece}</code>"
        if "s" in styles:
            piece = f"<del>{piece}</del>"
        if "i" in styles:
            piece = f"<em>{piece}</em>"
        if "b" in styles:
            piece = f"<strong>{piece}</strong>"
        href = safe_url(link) if link else None
        if href:
            piece = f'<a href="{html.escape(href)}" rel="noopener noreferrer">{piece}</a>'
        out.append(piece)
    return "".join(out)


def blocks_html(blocks):
    out = []
    for b in blocks:
        t = b["type"]
        if t == "heading":
            lv = b["level"]
            out.append(f'<h{lv} id="{html.escape(slug(b["text"]))}">'
                       f'{_inline_html(b["text"])}</h{lv}>')
        elif t == "para":
            out.append(f"<p>{_inline_html(b['text'])}</p>")
        elif t == "code":
            lang = re.sub(r"[^\w+#.-]", "", b["lang"])
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(b['text'])}</code></pre>")
        elif t == "hr":
            out.append("<hr>")
        elif t == "quote":
            out.append(f"<blockquote>{blocks_html(b['blocks'])}</blockquote>")
        elif t == "list":
            tag = "ol" if b["ordered"] else "ul"
            start = f' start="{b["start"]}"' if b["ordered"] and b["start"] != 1 else ""
            items = []
            for it in b["items"]:
                inner = it["blocks"]
                body = (_inline_html(inner[0]["text"]) + blocks_html(inner[1:])
                        if inner and inner[0]["type"] == "para" else blocks_html(inner))
                if it["check"] is None:
                    items.append(f"<li>{body}</li>")
                else:
                    box = "☑" if it["check"] else "☐"
                    label = "done" if it["check"] else "not done"
                    items.append(f'<li class="task"><span class="box" role="img" '
                                 f'aria-label="{label}">{box}</span>{body}</li>')
            out.append(f"<{tag}{start}>{''.join(items)}</{tag}>")
        elif t == "table":
            aligns = b["aligns"]

            def cells(row, tagname):
                return "".join(
                    f'<{tagname} style="text-align:{aligns[k] if k < len(aligns) else "left"}">'
                    f"{_inline_html(c)}</{tagname}>" for k, c in enumerate(row))
            body = "".join(f"<tr>{cells(r, 'td')}</tr>" for r in b["rows"])
            out.append(f"<table><thead><tr>{cells(b['head'], 'th')}</tr></thead>"
                       f"<tbody>{body}</tbody></table>")
    return "\n".join(out)


def to_html_page(src, title, script_nonce=None, reload_js=""):
    """A whole web page for the browser preview."""
    script = (f'<script nonce="{script_nonce}">{reload_js}</script>'
              if script_nonce and reload_js else "")
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(title)} (preview)</title><style>{PAGE_CSS}</style></head>"
            f"<body>\n{blocks_html(parse_blocks(src))}\n{script}</body></html>\n")


def csp_header(nonce):
    return ("default-src 'none'; img-src 'self' https: data:; style-src 'unsafe-inline'; "
            f"script-src 'nonce-{nonce}'; connect-src 'self'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'")


# ------------------------------------------------------------------ the preview pane
MAX_IMAGE_BYTES = 10 * 1024 * 1024


class MarkdownPreview(tk.Frame):
    """The formatted view of a Markdown document, shown beside the editor."""

    def __init__(self, app, parent):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.app = app
        self.doc = None
        self._job = None
        self._fonts = {}
        self._links = {}
        self._images = []
        self._marks = []       # (source line, text index) for scrolling along
        bar = tk.Frame(self)
        bar.pack(side="top", fill="x")
        self.bar = bar
        self.title = tk.Label(bar, text="PREVIEW", font=app.ui_small, anchor="w",
                              padx=8, pady=4)
        self.title.pack(side="left")
        self.close_btn = tk.Label(bar, text="×", font=app.ui_bold, padx=6, cursor="hand2")
        self.close_btn.pack(side="right")
        self.close_btn.bind("<Button-1>", lambda e: app.toggle_md_preview(False))
        self.browser_btn = tk.Label(bar, text="Open in Browser", font=app.ui_font, padx=8,
                                    cursor="hand2")
        self.browser_btn.pack(side="right")
        self.browser_btn.bind("<Button-1>", lambda e: app.open_md_in_browser())
        self.text = tk.Text(self, wrap="word", bd=0, highlightthickness=0, padx=18, pady=12,
                            cursor="arrow", takefocus=1, spacing1=2, spacing3=2)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        # read-only, but you can still move around and select with the keyboard
        self.text.bind("<Key>", self._readonly_key)
        for seq in ("<<Paste>>", "<<Cut>>", "<<Clear>>", "<<PasteSelection>>"):
            self.text.bind(seq, lambda e: "break")
        self.text.tag_bind("link", "<Enter>", self._link_enter)
        self.text.tag_bind("link", "<Leave>", self._link_leave)
        self.text.tag_bind("link", "<Button-1>", self._link_click)
        self.text.bind("<Return>", self._link_key)
        self.text.bind("<Configure>", self._resized, add="+")

    # -- keys
    def _readonly_key(self, e):
        nav = {"Up", "Down", "Left", "Right", "Prior", "Next", "Home", "End", "Tab",
               "ISO_Left_Tab", "F6", "F1", "F5", "F10", "Escape"}
        if e.keysym in nav or e.state & 0x4 and e.keysym.lower() in ("c", "a"):
            return None
        if e.state & 0x4 or e.state & 0x8 or e.keysym.startswith(("F", "Shift", "Control",
                                                                    "Alt", "Super")):
            return None
        return "break"

    # -- theme
    def apply_theme(self, t, code_font):
        self.t = t
        self.code_font = code_font
        bg, fg = t["bg"], t["fg"]
        for w in (self, self.bar, self.title, self.close_btn, self.browser_btn):
            w.configure(bg=t["gutter_bg"])
        for w in (self.title, self.close_btn, self.browser_btn):
            w.configure(fg=t["fg"])
        self.text.configure(bg=bg, fg=fg, insertbackground=t["cursor"],
                            selectbackground=t["select"], selectforeground=fg,
                            inactiveselectbackground=t["select"])
        self._fonts.clear()
        if self.doc is not None:
            self.render()

    def _font(self, size="body", b=False, i=False, mono=False):
        key = (size, b, i, mono)
        if key not in self._fonts:
            base = self.code_font if mono else self.app.ui_font
            body = abs(int(self.app.font.cget("size")))
            px = {"h1": 2.0, "h2": 1.6, "h3": 1.3, "h4": 1.12, "h5": 1.0, "h6": 0.92,
                  "body": 1.0}[size]
            sz = max(7, round(body * (0.95 if mono else 1.0) * px))
            self._fonts[key] = tkfont.Font(family=base.cget("family"), size=sz,
                                           weight="bold" if b else "normal",
                                           slant="italic" if i else "roman")
        return self._fonts[key]

    def _style_tag(self, size, styles, mono=False):
        b, i = "b" in styles, "i" in styles
        mono = mono or "code" in styles
        name = f"f-{size}-{int(b)}{int(i)}{int(mono)}"
        self.text.tag_configure(name, font=self._font(size, b, i, mono))
        return name

    # -- rendering
    def show(self, doc):
        self.doc = doc
        self.render()

    def schedule(self, doc):
        if doc is not self.doc:
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, self.render)

    def render(self):
        self._job = None
        doc = self.doc
        if doc is None or not hasattr(self, "t"):
            return
        t = self.t
        top = self.text.yview()[0]
        tx = self.text
        tx.delete("1.0", "end")
        self._links.clear()
        self._images.clear()
        self._marks = []
        for tag in tx.tag_names():
            if tag.startswith(("href-", "h-")):
                tx.tag_delete(tag)
        tx.tag_configure("link", foreground=t["defname"], underline=True)
        tx.tag_configure("strike", overstrike=True)
        tx.tag_configure("inlinecode", background=t["current_line"])
        tx.tag_configure("codeblock", background=t["gutter_bg"], lmargin1=12, lmargin2=12,
                         rmargin=12, spacing1=0, spacing3=0)
        tx.tag_configure("quote", foreground=t["comment"])
        tx.tag_configure("hr", foreground=t["gutter_fg"], justify="center")
        tx.tag_configure("note", foreground=t["comment"])
        tx.tag_configure("rule", font=self._font("h6"), spacing1=0, spacing3=6)
        tx.tag_configure("heading", foreground=t["fg"], spacing1=10, spacing3=4)
        self.title.configure(text="PREVIEW")
        src = doc.text.get("1.0", "end-1c")
        self._base = os.path.dirname(doc.path) if doc.path else None
        self._render_blocks(parse_blocks(src), depth=0, quote=0)
        tx.tag_raise("sel")
        tx.yview_moveto(top)

    def _rule(self):
        """A line across the pane (under big headings, and for ---), sized to fit."""
        width = max(120, self.text.winfo_width() - 2 * int(self.text.cget("padx")) - 24)
        self._rule_width = self.text.winfo_width()
        return "─" * max(4, width // max(1, self._font("h6").measure("─")))

    def _resized(self, e):
        if self.doc is not None and abs(e.width - getattr(self, "_rule_width", 0)) > 30:
            self.schedule(self.doc)

    def _margin_tag(self, depth, quote, hang=0):
        name = f"m-{depth}-{quote}-{hang}"
        left = 22 * depth + 16 * quote
        self.text.tag_configure(name, lmargin1=left, lmargin2=left + hang)
        return name

    def _insert_inline(self, text, size, extra, base_styles=frozenset(), mono=False):
        tx = self.text
        for piece, styles, link, img in parse_inline(text, frozenset(base_styles)):
            if img is not None:
                self._insert_image(piece, img, extra)
                continue
            tags = [self._style_tag(size, styles, mono)] + list(extra)
            if "code" in styles:
                tags.append("inlinecode")
            if "s" in styles:
                tags.append("strike")
            if link:
                n = len(self._links)
                self._links[f"href-{n}"] = link
                tags += ["link", f"href-{n}"]
            tx.insert("end", piece, tuple(tags))

    def _insert_image(self, alt, src, extra):
        tx = self.text
        url = safe_url(src, image=True)
        path = None
        if url and not urllib.parse.urlsplit(url).scheme and self._base:
            path = os.path.normpath(os.path.join(self._base, urllib.parse.unquote(url)))
        label = alt or os.path.basename(src or "") or "image"
        if path and path.lower().endswith((".png", ".gif")) and os.path.isfile(path):
            try:
                if os.path.getsize(path) <= MAX_IMAGE_BYTES:
                    img = tk.PhotoImage(master=self, file=path)
                    width = max(200, self.text.winfo_width() - 60)
                    factor = max(1, -(-img.width() // width))
                    if factor > 1:
                        img = img.subsample(factor, factor)
                    self._images.append(img)
                    tx.image_create("end", image=img, padx=2, pady=2)
                    return
            except (tk.TclError, OSError):
                pass
        note = ("🖼 " + label + (" (web image: Open in Browser to see it)"
                                 if url and urllib.parse.urlsplit(url).scheme else ""))
        tx.insert("end", note, ("note",) + tuple(extra))

    def _mark(self, line):
        self._marks.append((line, self.text.index("end-1c")))

    def _render_blocks(self, blocks, depth, quote):
        tx = self.text
        extra = ("quote",) if quote else ()
        for b in blocks:
            t = b["type"]
            if depth == 0 and quote == 0:
                self._mark(b["line"])
            margin = self._margin_tag(depth, quote)
            if t == "heading":
                size = f"h{b['level']}"
                anchor = f"h-{slug(b['text'])}"
                tx.mark_set(anchor, "end-1c")
                tx.mark_gravity(anchor, "left")
                self._insert_inline(b["text"], size, ("heading", margin) + extra, {"b"})
                tx.insert("end", "\n", ("heading", margin))
                if b["level"] <= 2:
                    tx.insert("end", self._rule() + "\n", ("hr", "rule", margin))
            elif t == "para":
                self._insert_inline(b["text"], "body", (margin,) + extra)
                tx.insert("end", "\n\n", (margin,))
            elif t == "code":
                body = b["text"] or " "
                tx.insert("end", body + "\n", (self._style_tag("body", (), True), "codeblock",
                                              margin))
                tx.insert("end", "\n", (margin,))
            elif t == "hr":
                tx.insert("end", self._rule() + "\n\n", ("hr", "rule", margin))
            elif t == "quote":
                self._render_blocks(b["blocks"], depth, quote + 1)
            elif t == "list":
                for k, it in enumerate(b["items"]):
                    if it["check"] is not None:
                        bullet = "☑ " if it["check"] else "☐ "
                    elif b["ordered"]:
                        bullet = f"{b['start'] + k}. "
                    else:
                        bullet = ("•", "◦", "▪")[depth % 3] + " "
                    hang = self._font().measure(bullet)
                    mtag = self._margin_tag(depth, quote, hang)
                    tx.insert("end", bullet, (self._style_tag("body", ()), mtag) + extra)
                    inner = it["blocks"]
                    if inner and inner[0]["type"] == "para":
                        self._insert_inline(inner[0]["text"], "body", (mtag,) + extra)
                        tx.insert("end", "\n", (mtag,))
                        rest = inner[1:]
                    else:
                        tx.insert("end", "\n", (mtag,))
                        rest = inner
                    if rest:
                        self._render_blocks(rest, depth + 1, quote)
                if depth == 0:
                    tx.insert("end", "\n")
            elif t == "table":
                self._render_table(b, margin, extra)

    def _render_table(self, b, margin, extra):
        tx = self.text
        rows = [[plain_text(c) for c in b["head"]]] + [[plain_text(c) for c in r]
                                                        for r in b["rows"]]
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        widths = [min(40, max(len(r[k]) for r in rows)) for k in range(ncol)]
        aligns = b["aligns"] + ["left"] * ncol

        def fmt(row):
            out = []
            for k, c in enumerate(row):
                c = c[:40]
                a = aligns[k]
                out.append(c.rjust(widths[k]) if a == "right" else
                           c.center(widths[k]) if a == "center" else c.ljust(widths[k]))
            return "│ " + " │ ".join(out) + " │"
        mono = self._style_tag("body", (), True)
        bold = self._style_tag("body", {"b"}, True)
        tx.insert("end", fmt(rows[0]) + "\n", (bold, margin) + extra)
        tx.insert("end", "├─" + "─┼─".join("─" * w for w in widths) + "─┤\n",
                  (mono, margin) + extra)
        for r in rows[1:]:
            tx.insert("end", fmt(r) + "\n", (mono, margin) + extra)
        tx.insert("end", "\n", (margin,))

    # -- following the editor
    def sync_to_line(self, line):
        """Scroll so the block at (or just before) this file line is at the top."""
        best = None
        for ln, idx in self._marks:
            if ln <= line:
                best = idx
            else:
                break
        if best:
            self.text.yview(best)
        elif self._marks:
            self.text.yview_moveto(0)

    def current_line_text(self):
        return self.text.get("insert linestart", "insert lineend")

    # -- links
    def _href_at(self, index):
        for tag in self.text.tag_names(index):
            if tag in self._links:
                return self._links[tag]
        return None

    def _link_enter(self, e):
        self.text.configure(cursor="hand2")
        href = self._href_at(f"@{e.x},{e.y}")
        if href:
            self.app.flash_status(f"Link: {href}", 4)

    def _link_leave(self, e):
        self.text.configure(cursor="arrow")

    def _link_click(self, e):
        href = self._href_at(f"@{e.x},{e.y}")
        if href:
            self.follow(href)
        return "break"

    def _link_key(self, e):
        href = self._href_at("insert")
        if href:
            self.follow(href)
        return "break"

    def follow(self, href):
        """Open a link: web/email in the browser, #heading here, a file next to this one
        in PyEditor. Anything else (javascript:, file:, ...) is ignored."""
        url = safe_url(href)
        if not url:
            self.app.flash_status("That link was blocked: it isn't a web, email or file link.", 5)
            return
        parts = urllib.parse.urlsplit(url)
        if parts.scheme in SAFE_SCHEMES:
            webbrowser.open(url)
            self.app.flash_status(f"Opened {url} in your browser.", 4)
            return
        if url.startswith("#"):
            mark = f"h-{slug(urllib.parse.unquote(url[1:]).replace('-', ' '))}"
            alt = f"h-{urllib.parse.unquote(url[1:]).lower()}"
            for m in (alt, mark):
                if m in self.text.mark_names():
                    self.text.yview(m)
                    return
            self.app.flash_status(f"No heading called {url} on this page.", 4)
            return
        if not self._base:
            self.app.flash_status("Save the file first, so links to other files can be found.", 5)
            return
        path = os.path.normpath(os.path.join(self._base, urllib.parse.unquote(parts.path)))
        if os.path.isfile(path):
            self.app.open_file(path)
        else:
            self.app.flash_status(f"Can't find {parts.path}.", 5)
