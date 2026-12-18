"""Beginner-friendly checks for web pages, built into PyEditor (nothing to install).

JavaScript (like the Python warnings):
- names that aren't defined anywhere (usually a typo: "documnet"), with a suggestion
- variables that get a value but are never used
- `=` where a comparison was meant (`if (x = 5)`), and `==` instead of `===`
- missing semicolons that change what the code means (a line starting with ( [ or `,
  and `return` on a line of its own)

HTML and CSS:
- links, scripts, stylesheets and pictures pointing at files that don't exist
- pictures without alt text (screen readers need it)
- misspelled tags (<dvi>) and CSS properties (colr:), and colors that aren't colors
- classes used in the page that no CSS on the page defines

Everything here only reads: your page's text, and whether files exist next to it.
"""
import difflib
import os
import re
import urllib.parse
from html.parser import HTMLParser

MAX_SIZE = 400_000          # bigger files get only the basic checks
MAX_PROBLEMS = 200

# ---------------------------------------------------------------- word lists
JS_KEYWORDS = set("""break case catch class const continue debugger default delete do else
export extends finally for function if import in instanceof let new return super switch
this throw try typeof var void while with yield async await of static get set true false
null undefined NaN Infinity from as enum implements interface package private protected
public arguments""".split())

# names that exist without being declared (browser, Node.js and the language itself)
JS_GLOBALS = set("""window document console alert confirm prompt setTimeout setInterval
clearTimeout clearInterval requestAnimationFrame cancelAnimationFrame requestIdleCallback
cancelIdleCallback fetch localStorage sessionStorage navigator location history screen
performance crypto parseInt parseFloat isNaN isFinite encodeURIComponent decodeURIComponent
encodeURI decodeURI escape unescape globalThis self structuredClone queueMicrotask atob btoa
getComputedStyle matchMedia scrollTo scrollBy scroll open close print stop focus blur
innerWidth innerHeight outerWidth outerHeight scrollX scrollY pageXOffset pageYOffset
screenX screenY screenLeft screenTop devicePixelRatio origin name event top parent frames
opener closed length status customElements indexedDB caches speechSynthesis visualViewport
isSecureContext reportError createImageBitmap postMessage addEventListener
removeEventListener dispatchEvent getSelection find external frameElement menubar toolbar
locationbar personalbar scrollbars statusbar trustedTypes crossOriginIsolated
require module exports process global setImmediate clearImmediate __dirname __filename
eval Math JSON Reflect Atomics Intl WebAssembly""".split())

JS_CAP_GLOBALS = set("""Object Array String Number Boolean Symbol BigInt Promise Date RegExp
Map Set WeakMap WeakSet WeakRef FinalizationRegistry Error TypeError RangeError SyntaxError
ReferenceError EvalError URIError AggregateError Proxy Function ArrayBuffer SharedArrayBuffer
DataView Int8Array Uint8Array Uint8ClampedArray Int16Array Uint16Array Int32Array Uint32Array
Float32Array Float64Array BigInt64Array BigUint64Array Iterator Image Audio Option Event
CustomEvent KeyboardEvent MouseEvent PointerEvent TouchEvent FocusEvent InputEvent WheelEvent
DragEvent ClipboardEvent ErrorEvent MessageEvent ProgressEvent AnimationEvent
TransitionEvent SubmitEvent EventTarget Node Element HTMLElement HTMLDocument Document
DocumentFragment Text Comment Window Navigator Location History Screen Storage URL
URLSearchParams Headers Request Response FormData Blob File FileReader FileList XMLHttpRequest
WebSocket EventSource Worker SharedWorker ServiceWorker BroadcastChannel MessageChannel
MessagePort AbortController AbortSignal TextEncoder TextDecoder DOMParser XMLSerializer
MutationObserver IntersectionObserver ResizeObserver PerformanceObserver Notification
Geolocation CanvasRenderingContext2D OffscreenCanvas ImageData ImageBitmap Path2D
WebGLRenderingContext WebGL2RenderingContext AudioContext OfflineAudioContext MediaStream
MediaRecorder Range Selection NodeList HTMLCollection DOMRect DOMException Crypto
CryptoKey SubtleCrypto Animation KeyframeEffect CSS CSSStyleSheet Buffer""".split())

HTML_TAGS = set("""a abbr address area article aside audio b base bdi bdo blockquote body br
button canvas caption cite code col colgroup data datalist dd del details dfn dialog div dl
dt em embed fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 head header hgroup hr
html i iframe img input ins kbd label legend li link main map mark menu meta meter nav
noscript object ol optgroup option output p param picture pre progress q rp rt ruby s samp
script search section select slot small source span strong style sub summary sup table tbody
td template textarea tfoot th thead time title tr track u ul var video wbr
svg path g circle rect line polyline polygon ellipse text tspan defs use symbol
lineargradient radialgradient stop clippath mask pattern image foreignobject filter marker
title desc math mi mn mo mrow msup msub mfrac msqrt mtext""".split())

CSS_PROPERTIES = set("""accent-color align-content align-items align-self all animation
animation-composition animation-delay animation-direction animation-duration
animation-fill-mode animation-iteration-count animation-name animation-play-state
animation-timing-function appearance aspect-ratio backdrop-filter backface-visibility
background background-attachment background-blend-mode background-clip background-color
background-image background-origin background-position background-position-x
background-position-y background-repeat background-size block-size border border-block
border-block-color border-block-end border-block-start border-block-style
border-block-width border-bottom border-bottom-color border-bottom-left-radius
border-bottom-right-radius border-bottom-style border-bottom-width border-collapse
border-color border-end-end-radius border-end-start-radius border-image border-image-outset
border-image-repeat border-image-slice border-image-source border-image-width border-inline
border-inline-color border-inline-end border-inline-start border-inline-style
border-inline-width border-left border-left-color border-left-style border-left-width
border-radius border-right border-right-color border-right-style border-right-width
border-spacing border-start-end-radius border-start-start-radius border-style border-top
border-top-color border-top-left-radius border-top-right-radius border-top-style
border-top-width border-width bottom box-decoration-break box-shadow box-sizing
break-after break-before break-inside caption-side caret-color clear clip clip-path
clip-rule color color-scheme column-count column-fill column-gap column-rule
column-rule-color column-rule-style column-rule-width column-span column-width columns
contain contain-intrinsic-size contain-intrinsic-width contain-intrinsic-height container
container-name container-type content content-visibility counter-increment counter-reset
counter-set cursor direction display empty-cells fill fill-opacity fill-rule filter flex
flex-basis flex-direction flex-flow flex-grow flex-shrink flex-wrap float flood-color
flood-opacity font font-family font-feature-settings font-kerning font-language-override
font-optical-sizing font-palette font-size font-size-adjust font-stretch font-style
font-synthesis font-variant font-variant-alternates font-variant-caps
font-variant-east-asian font-variant-ligatures font-variant-numeric font-variant-position
font-variation-settings font-weight forced-color-adjust gap grid grid-area grid-auto-columns
grid-auto-flow grid-auto-rows grid-column grid-column-end grid-column-gap grid-column-start
grid-gap grid-row grid-row-end grid-row-gap grid-row-start grid-template
grid-template-areas grid-template-columns grid-template-rows hanging-punctuation height
hyphenate-character hyphens image-orientation image-rendering inline-size inset
inset-block inset-block-end inset-block-start inset-inline inset-inline-end
inset-inline-start isolation justify-content justify-items justify-self left letter-spacing
lighting-color line-break line-clamp line-height list-style list-style-image
list-style-position list-style-type margin margin-block margin-block-end margin-block-start
margin-bottom margin-inline margin-inline-end margin-inline-start margin-left margin-right
margin-top marker marker-end marker-mid marker-start mask mask-clip mask-composite
mask-image mask-mode mask-origin mask-position mask-repeat mask-size mask-type
math-depth math-style max-block-size max-height max-inline-size max-width min-block-size
min-height min-inline-size min-width mix-blend-mode object-fit object-position offset
offset-anchor offset-distance offset-path offset-position offset-rotate opacity order
orphans outline outline-color outline-offset outline-style outline-width overflow
overflow-anchor overflow-block overflow-clip-margin overflow-inline overflow-wrap
overflow-x overflow-y overscroll-behavior overscroll-behavior-block
overscroll-behavior-inline overscroll-behavior-x overscroll-behavior-y padding
padding-block padding-block-end padding-block-start padding-bottom padding-inline
padding-inline-end padding-inline-start padding-left padding-right padding-top page
page-break-after page-break-before page-break-inside paint-order perspective
perspective-origin place-content place-items place-self pointer-events position
print-color-adjust quotes r resize right rotate row-gap ruby-align ruby-position rx ry
scale scroll-behavior scroll-margin scroll-margin-block scroll-margin-bottom
scroll-margin-inline scroll-margin-left scroll-margin-right scroll-margin-top
scroll-padding scroll-padding-block scroll-padding-bottom scroll-padding-inline
scroll-padding-left scroll-padding-right scroll-padding-top scroll-snap-align
scroll-snap-stop scroll-snap-type scrollbar-color scrollbar-gutter scrollbar-width
shape-image-threshold shape-margin shape-outside shape-rendering speak stop-color
stop-opacity stroke stroke-dasharray stroke-dashoffset stroke-linecap stroke-linejoin
stroke-miterlimit stroke-opacity stroke-width tab-size table-layout text-align
text-align-last text-anchor text-combine-upright text-decoration text-decoration-color
text-decoration-line text-decoration-skip-ink text-decoration-style
text-decoration-thickness text-emphasis text-emphasis-color text-emphasis-position
text-emphasis-style text-indent text-justify text-orientation text-overflow
text-rendering text-shadow text-size-adjust text-transform text-underline-offset
text-underline-position text-wrap text-wrap-mode text-wrap-style top touch-action
transform transform-box transform-origin transform-style transition transition-behavior
transition-delay transition-duration transition-property transition-timing-function
translate unicode-bidi user-select vector-effect vertical-align view-transition-name
visibility white-space white-space-collapse widows width will-change word-break
word-spacing word-wrap writing-mode x y z-index zoom src font-display unicode-range
size ascent-override descent-override line-gap-override""".split())

CSS_COLORS = set("""aliceblue antiquewhite aqua aquamarine azure beige bisque black
blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse chocolate coral
cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen
darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon
darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink
deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro
ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo
ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen
lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime limegreen linen
magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen
mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream
mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown
seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen
steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow
yellowgreen transparent currentcolor""".split())
CSS_WIDE = {"inherit", "initial", "unset", "revert", "revert-layer", "none", "auto"}
CSS_SYSTEM_COLORS = set("""canvas canvastext linktext visitedtext activetext buttonface
buttontext buttonborder field fieldtext highlight highlighttext selecteditem
selecteditemtext mark marktext graytext accentcolor accentcolortext""".split())
COLOR_PROPS = {"color", "background-color", "border-color", "border-top-color",
               "border-right-color", "border-bottom-color", "border-left-color",
               "outline-color", "text-decoration-color", "caret-color", "accent-color",
               "column-rule-color", "fill", "stroke", "stop-color", "flood-color",
               "lighting-color", "text-emphasis-color"}


def suggest(word, choices, cutoff=0.75):
    """The closest known word, for "did you mean ...?"."""
    m = difflib.get_close_matches(word, choices, n=1, cutoff=cutoff)
    return m[0] if m else None


def _line_of(src, pos):
    return src.count("\n", 0, pos) + 1


# ================================================================ JavaScript
_JS_TOKEN = re.compile(r"""
    (?P<ws>[ \t\r\f\v\u00a0\ufeff]+)
  | (?P<nl>\n)
  | (?P<comment>//[^\n]*|/\*.*?(?:\*/|\Z))
  | (?P<string>"(?:[^"\\\n]|\\.)*(?:"|$)|'(?:[^'\\\n]|\\.)*(?:'|$))
  | (?P<tick>`)
  | (?P<number>(?:0[xX][\da-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|(?:\d[\d_]*\.?[\d_]*|\.\d[\d_]*)(?:[eE][+-]?\d+)?)n?)
  | (?P<name>\#?[A-Za-z_$\u00c0-\uffff][\w$\u00c0-\uffff]*)
  | (?P<punct>>>>=|\.\.\.|===|!==|\*\*=|<<=|>>=|>>>|\?\?=|&&=|\|\|=|=>|==|!=|<=|>=|&&|\|\||\?\?|\?\.(?!\d)|\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|\*\*|<<|>>|[{}()\[\];,.<>+\-*/%&|^!~?:=@])
  | (?P<other>.)
""", re.S | re.X)

# after these, a / starts a regular expression instead of dividing
_REGEX_AFTER = set("( , = : [ ! & | ? { } ; + - * % < > ~ ^ => == === != !== <= >= && || ?? "
                   "+= -= *= /= %= **= return typeof case do else in instanceof new delete "
                   "void throw yield await of".split())


class Tok:
    __slots__ = ("kind", "text", "pos", "line", "depth")

    def __init__(self, kind, text, pos, line):
        self.kind, self.text, self.pos, self.line = kind, text, pos, line
        self.depth = 0

    def __repr__(self):
        return f"Tok({self.kind},{self.text!r},{self.line})"


def js_tokens(src, start=0, end=None):
    """Tokens of JavaScript code (comments and spaces left out; new lines kept as "nl").
    The code inside `${ }` in template strings is read as code too."""
    end = len(src) if end is None else end
    out = []
    i = start
    line = _line_of(src, start)
    stack = []                 # braces opened inside template strings: "${" or "{"
    prev = None                # last meaningful token, to tell / from a regex

    def add(kind, text, pos, at_line=None):
        nonlocal prev
        t = Tok(kind, text, pos, line if at_line is None else at_line)
        out.append(t)
        if kind != "nl":
            prev = t

    def template(i):
        """Read template text from i (just after ` or }) up to ` or ${. Returns the new
        position and whether a ${ was found."""
        nonlocal line
        j = i
        while j < end:
            c = src[j]
            if c == "\\":
                j += 2
                continue
            if c == "`":
                line += src.count("\n", i, j)
                return j + 1, False
            if c == "$" and j + 1 < end and src[j + 1] == "{":
                line += src.count("\n", i, j)
                return j + 2, True
            j += 1
        line += src.count("\n", i, end)
        return end, False

    while i < end:
        if len(out) > 200_000:
            break
        m = _JS_TOKEN.match(src, i, end)
        if not m:
            break
        kind = m.lastgroup
        text = m.group()
        if kind == "ws":
            i = m.end()
            continue
        if kind == "nl":
            add("nl", "\n", i)
            line += 1
            i = m.end()
            continue
        if kind == "comment":
            line += text.count("\n")
            i = m.end()
            continue
        if kind == "tick":
            pos, first = i, line
            i, more = template(i + 1)
            add("string", "`", pos, first)
            if more:
                stack.append("${")
            continue
        if kind == "punct" and text == "/" or kind == "punct" and text == "/=":
            if prev is None or (prev.text in _REGEX_AFTER and prev.kind != "string"):
                # a regular expression: up to the closing / (not inside [ ])
                j, cls = i + 1, False
                while j < end and src[j] != "\n":
                    c = src[j]
                    if c == "\\":
                        j += 2
                        continue
                    if c == "[":
                        cls = True
                    elif c == "]":
                        cls = False
                    elif c == "/" and not cls:
                        break
                    j += 1
                j += 1
                while j < end and (src[j].isalnum() or src[j] == "_"):
                    j += 1
                add("regex", src[i:j], i)
                i = j
                continue
        if kind == "punct" and text == "{" and stack:
            stack.append("{")
        if kind == "punct" and text == "}" and stack:
            top = stack.pop()
            if top == "${":
                pos, first = i, line
                i, more = template(i + 1)
                add("string", "}`", pos, first)      # the template carries on
                if more:
                    stack.append("${")
                continue
        add(kind, text, i)
        if kind == "string":
            line += text.count("\n")           # a string continued with \ at line end
        i = m.end()
    return out


def _skip_group(toks, i):
    """From an opening bracket at i, the index just after its match."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    want = [pairs[toks[i].text]]
    i += 1
    while i < len(toks) and want:
        t = toks[i].text
        if toks[i].kind == "punct":
            if t in pairs:
                want.append(pairs[t])
            elif t in (")", "]", "}"):
                want.pop()
        i += 1
    return i


class JSAnalysis:
    """Which names a piece of JavaScript declares, and which it uses (with lines)."""

    def __init__(self, toks):
        self.toks = [t for t in toks]
        self.code = [t for t in toks if t.kind != "nl"]
        self.declared = {}       # name -> (line, kind)   kind: var / function / param ...
        self.decl_positions = set()
        self.uses = []           # (name, line, index)
        self.skip = set()        # token indexes that are not uses (names, keys...)
        self.depth = 0           # how many { } we're inside while reading
        self.in_array = 0        # inside a [a, b] destructuring pattern
        self._analyse()

    def declare(self, i, kind):
        t = self.code[i]
        if t.kind == "name" and t.text not in JS_KEYWORDS:
            if kind == "var" and (self.depth == 0 or self.in_array):
                kind = "top"      # might be used by the page's other scripts: not "unused"
            self.declared.setdefault(t.text, (t.line, kind))
            self.decl_positions.add(i)
            self.skip.add(i)

    def pattern(self, i, kind):
        """A binding: a name, or a { } / [ ] destructuring pattern. Returns the index after."""
        code = self.code
        if i >= len(code):
            return i
        t = code[i]
        if t.kind == "name":
            self.declare(i, kind)
            return i + 1
        if t.text not in ("{", "["):
            return i
        close = "}" if t.text == "{" else "]"
        obj = t.text == "{"
        self.in_array += 0 if obj else 1
        try:
            return self._pattern_body(i + 1, kind, close, obj)
        finally:
            self.in_array -= 0 if obj else 1

    def _pattern_body(self, i, kind, close, obj):
        code = self.code
        while i < len(code) and code[i].text != close:
            c = code[i]
            if c.text == ",":
                i += 1
                continue
            if c.text == "...":
                i = self.pattern(i + 1, kind)
                continue
            if obj:
                # key: binding   |   key = default   |   key
                if c.kind in ("name", "string", "number"):
                    if i + 1 < len(code) and code[i + 1].text == ":":
                        self.skip.add(i)
                        i = self.pattern(i + 2, kind)
                    else:
                        self.declare(i, kind)
                        i += 1
                elif c.text == "[":                       # [computed]: binding
                    i = _skip_group(code, i)
                    if i < len(code) and code[i].text == ":":
                        i = self.pattern(i + 1, kind)
                else:
                    i += 1
            else:
                j = self.pattern(i, kind)
                i = j if j > i else i + 1           # always move on, even on odd code
            if i < len(code) and code[i].text == "=":   # a default value: skip it
                i = self._skip_expr(i + 1, (",", close))
        return i + 1

    def _skip_expr(self, i, stops):
        code = self.code
        while i < len(code):
            t = code[i]
            if t.kind == "punct" and t.text in stops:
                return i
            if t.kind == "punct" and t.text in ("(", "[", "{"):
                i = _skip_group(code, i)
                continue
            i += 1
        return i

    def params(self, i):
        """The ( ... ) of a function at i: its parameters."""
        code = self.code
        end = _skip_group(code, i) - 1
        j = i + 1
        while j < end:
            before = j
            if code[j].text == ",":
                j += 1
                continue
            if code[j].text == "...":
                j += 1
            j = self.pattern(j, "param")
            if j < end and code[j].text == "=":
                j = self._skip_expr(j + 1, (",", ")"))
            elif j < end and code[j].text not in (",", ")"):
                j += 1
            if j <= before:
                j = before + 1                # odd code: always move on
        return end + 1

    def _analyse(self):
        code = self.code
        n = len(code)
        braces = []              # kinds of the open { }: class / object / block
        for i, t in enumerate(code):
            txt = t.text
            prev = code[i - 1] if i else None
            if t.kind == "punct":
                if txt == "{":
                    if prev and prev.text not in (")", "=>") and (
                            prev.text in ("=", "(", ",", ":", "[", "return", "?", "||",
                                          "&&", "??", "...", "=>")
                            or prev.kind == "punct" and prev.text in ("+", "-", "!")):
                        kind = "object"
                    elif self._class_brace(i):
                        kind = "class"
                    else:
                        kind = "block"
                    braces.append(kind)
                    self.depth = len(braces)
                elif txt == "}" and braces:
                    braces.pop()
                    self.depth = len(braces)
                elif txt == "=>":
                    # arrow function parameters: x => ... or (a, b) => ...
                    if prev and prev.kind == "name":
                        self.declare(i - 1, "param")
                    elif prev and prev.text == ")":
                        j = i - 1
                        depth = 0
                        while j >= 0:
                            if code[j].text == ")":
                                depth += 1
                            elif code[j].text == "(":
                                depth -= 1
                                if depth == 0:
                                    break
                            j -= 1
                        if j >= 0:
                            self.params(j)
                continue
            if t.kind != "name":
                continue
            nxt = code[i + 1] if i + 1 < n else None
            if txt in ("get", "set", "static", "async") and nxt and nxt.text == "(" and \
                    braces and braces[-1] in ("class", "object"):
                self.params(i + 1)         # a method called get/set: set(value) { ... }
                continue
            if txt in ("var", "let", "const"):
                if txt == "let" and nxt and nxt.kind == "punct" and nxt.text not in ("{", "["):
                    continue
                self._declarators(i + 1)
            elif txt == "function":
                j = i + 1
                if j < n and code[j].text == "*":
                    j += 1
                if j < n and code[j].kind == "name":
                    self.declare(j, "function")
                    j += 1
                if j < n and code[j].text == "(":
                    self.params(j)
            elif txt == "class" and nxt and nxt.kind == "name" and nxt.text != "extends":
                self.declare(i + 1, "class")
            elif txt == "catch" and nxt and nxt.text == "(":
                self.pattern(i + 2, "param")
            elif txt == "import" and (not prev or prev.text != "."):
                self._import(i + 1)
            elif txt in ("typeof",) and nxt and nxt.kind == "name":
                self.skip.add(i + 1)       # typeof x is safe even when x doesn't exist
            if i in self.skip or txt in JS_KEYWORDS or txt.startswith("#"):
                continue
            if prev and prev.text in (".", "?."):
                continue                   # a property: obj.name
            if nxt and nxt.text == ":" and prev and prev.text in ("{", ",") and (
                    braces and braces[-1] == "object"):
                continue                   # a key in { key: value }
            if braces and braces[-1] in ("class", "object") and nxt and nxt.text == "(" and \
                    prev and (prev.text in ("{", ",", ";", "}", "static", "async", "get",
                                            "set", "*") or prev.line < t.line):
                self.params(i + 1)         # a method: name(params) { ... }
                continue
            if prev and prev.text in ("break", "continue") and prev.line == t.line:
                continue                   # break outer; (a label)
            if braces and braces[-1] == "class" and prev and (
                    prev.text in ("{", "}", ";", "static") or prev.line < t.line):
                continue                   # a class field: name = value
            if nxt and nxt.text == ":" and prev and prev.text in (";", "{", "}") and (
                    not braces or braces[-1] == "block"):
                continue                   # a label: outer: for (...)
            self.uses.append((txt, t.line, i))

    def _class_brace(self, i):
        code = self.code
        j = i - 1
        steps = 0
        while j >= 0 and steps < 12:
            if code[j].text == "class":
                return True
            if code[j].text in (";", "{", "}", "(", ")", "="):
                return code[j].text == "=" and False
            j -= 1
            steps += 1
        return False

    def _declarators(self, i):
        """After var/let/const: one or more `pattern [= value]`, separated by commas."""
        code = self.code
        n = len(code)
        while i < n:
            i = self.pattern(i, "var")
            if i < n and code[i].text in ("of", "in"):
                return
            if i < n and code[i].text == "=":
                i = self._skip_expr_decl(i + 1)
            if i < n and code[i].text == ",":
                i += 1
                continue
            return

    def _skip_expr_decl(self, i):
        """Skip a declared value up to the , or ; that ends it (or a new statement on the
        next line)."""
        code = self.code
        n = len(code)
        while i < n:
            t = code[i]
            if t.kind == "punct" and t.text in (",", ";", ")"):
                return i
            if t.kind == "punct" and t.text in ("(", "[", "{"):
                i = _skip_group(code, i)
                continue
            if i + 1 < n and code[i + 1].line > t.line and _ends_value(t) and \
                    _starts_statement(code[i + 1]):
                return i + 1
            i += 1
        return i

    def _import(self, i):
        code = self.code
        n = len(code)
        if i < n and code[i].text == "(":
            return                         # import("x") is a call
        while i < n and code[i].text not in ("from", ";") and code[i].kind != "string":
            t = code[i]
            if t.text == "{":
                j = i + 1
                while j < n and code[j].text != "}":
                    if code[j].kind == "name" and code[j].text != "as":
                        if j + 1 < n and code[j + 1].text == "as":
                            self.skip.add(j)
                        else:
                            self.declare(j, "import")
                    j += 1
                i = j + 1
                continue
            if t.kind == "name" and t.text not in ("as", "type"):
                self.declare(i, "import")
            i += 1


def _ends_value(t):
    return (t.kind in ("name", "number", "string", "regex") and t.text not in
            ("return", "typeof", "new", "delete", "void", "in", "of", "instanceof", "else",
             "case", "do", "throw", "yield", "await")) or t.text in (")", "]", "++", "--")


def _starts_statement(t):
    return t.kind == "name" and t.text in ("var", "let", "const", "function", "class", "if",
                                           "for", "while", "return", "do", "switch", "try",
                                           "throw", "import", "export", "break", "continue")


def js_warnings(src, start=0, end=None, known=(), used_elsewhere=(), lang_note=""):
    """Warnings for JavaScript in src[start:end]. `known`: names declared in the page's
    other scripts; `used_elsewhere`: names its HTML uses (onclick="go()")."""
    end = len(src) if end is None else end
    if end - start > MAX_SIZE:
        return []
    toks = js_tokens(src, start, end)
    a = JSAnalysis(toks)
    problems = []
    known = set(known)
    declared = set(a.declared)
    # 1. names that don't exist
    told = set()
    for name, line, _i in a.uses:
        if name in declared or name in known or name in JS_GLOBALS or name in JS_CAP_GLOBALS:
            continue
        if name.startswith("on") and name.islower():
            continue                         # onclick, onload ... (window events)
        if name in told:
            continue
        pool = declared | known | JS_GLOBALS | JS_CAP_GLOBALS
        guess = suggest(name, pool, 0.7)
        if name[:1].isupper() and not guess:
            continue                         # probably a browser feature this list lacks
        told.add(name)
        nxt = a.code[_i + 1] if _i + 1 < len(a.code) else None
        if nxt is not None and nxt.text == "=" and not guess:
            msg = (f"'{name}' is given a value without let, const or var: add 'let' the "
                   f"first time (otherwise it quietly becomes a global variable)")
        else:
            msg = f"'{name}' isn't defined" + (f": did you mean '{guess}'?" if guess else
                                                " (a typo, or used before it's created?)")
        problems.append({"kind": "warning", "line": line, "message": msg})
    # 2. variables never used
    used = {u[0] for u in a.uses} | set(used_elsewhere)
    for name, (line, kind) in a.declared.items():
        if kind != "var" or name in used or name.startswith("_") or name.endswith("_"):
            continue
        if re.search(r"\bexport\b", src[start:end]) and re.search(
                r"\bexport\s+(?:const|let|var)\s+" + re.escape(name) + r"\b|\bexport\s*\{[^}]*\b"
                + re.escape(name) + r"\b", src[start:end]):
            continue
        problems.append({"kind": "warning", "line": line,
                         "message": f"'{name}' is created but never used"})
    problems += _js_style(a.code)
    return problems[:MAX_PROBLEMS]


def _js_style(code):
    """= instead of ===, == instead of ===, and missing semicolons that matter."""
    problems = []
    n = len(code)
    for i, t in enumerate(code):
        if t.kind == "name" and t.text in ("if", "while") and i + 1 < n and code[i + 1].text == "(":
            end = _skip_group(code, i + 1) - 1
            depth = 0
            for j in range(i + 2, end):
                c = code[j]
                if c.text in ("(", "[", "{"):
                    depth += 1
                elif c.text in (")", "]", "}"):
                    depth -= 1
                elif c.text == "=" and depth == 0:
                    left = code[j - 1].text if j else ""
                    problems.append({"kind": "warning", "line": c.line,
                                     "message": f"'=' puts a value into {left} here: if you "
                                                f"meant to compare, use '==='"})
                    break
        if t.kind == "punct" and t.text in ("==", "!="):
            nxt = code[i + 1].text if i + 1 < n else ""
            prv = code[i - 1].text if i else ""
            if "null" in (nxt, prv):
                continue                     # x == null is a common, safe idiom
            better = "===" if t.text == "==" else "!=="
            problems.append({"kind": "warning", "line": t.line,
                             "message": f"Use '{better}' instead of '{t.text}' ('{t.text}' "
                                        f"converts types first, so 0 == \"\" is true)"})
        if t.kind == "name" and t.text == "return" and i + 1 < n:
            nxt = code[i + 1]
            if nxt.line > t.line and nxt.text not in ("}", ";") and not _starts_statement(nxt):
                problems.append({"kind": "warning", "line": t.line,
                                 "message": "'return' on a line by itself gives back "
                                            "undefined: JavaScript ends the line there. Put "
                                            "the value on the same line as return"})
    # a line that runs into the next: JavaScript joins them when the next starts with ( [ `
    control = set()             # the ) that closes if (...), while (...), for (...)
    for i, t in enumerate(code):
        if t.kind == "name" and t.text in ("if", "while", "for", "with") and i + 1 < n and \
                code[i + 1].text == "(":
            control.add(_skip_group(code, i + 1) - 1)
    depth = 0
    for i, t in enumerate(code):
        if t.kind == "punct" and t.text in ("(", "["):
            depth += 1
        elif t.kind == "punct" and t.text in (")", "]"):
            depth = max(0, depth - 1)
        if i + 1 >= n or depth:
            continue
        nxt = code[i + 1]
        if i in control or t.kind == "string" and t.text == "}`" and False:
            continue
        if nxt.line > t.line and _ends_value(t) and (
                nxt.text in ("(", "[") or nxt.kind == "string" and nxt.text == "`"):
            if t.kind == "name" and t.text in JS_KEYWORDS and t.text not in (
                    "this", "true", "false", "null", "undefined", "super"):
                continue
            problems.append({"kind": "warning", "line": t.line,
                             "message": f"This line runs into line {nxt.line} (it starts "
                                        f"with {nxt.text}): add ';' at the end of this line"})
    return problems


def js_top_names(src, start=0, end=None):
    """Names a script declares (to know them in the page's other scripts)."""
    end = len(src) if end is None else end
    if end - start > MAX_SIZE:
        return set()
    return set(JSAnalysis(js_tokens(src, start, end)).declared)


# ================================================================ HTML
_SKIP_URL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#|\{\{|\$\{|<)")
URL_ATTRS = {("img", "src"), ("script", "src"), ("link", "href"), ("a", "href"),
             ("source", "src"), ("audio", "src"), ("video", "src"), ("video", "poster"),
             ("iframe", "src"), ("embed", "src"), ("track", "src"), ("input", "src"),
             ("object", "data"), ("img", "srcset"), ("source", "srcset")}


def local_target(url, page_path, site_root=None):
    """The file a link in a page points to, or None for web addresses, #anchors and such.
    Returns (path, shown) where shown is how to name it to you."""
    url = (url or "").strip()
    if not url or _SKIP_URL.match(url) or len(url) > 1000:
        return None
    url = url.split("#", 1)[0].split("?", 1)[0]
    if not url:
        return None
    rel = urllib.parse.unquote(url)
    if "\x00" in rel or "\\" in rel:
        # never \\server\share: on Windows even checking whether it exists would contact
        # that computer (and could give away your login)
        return None
    top = site_root or os.path.dirname(page_path)
    if rel.startswith("/"):
        if not site_root:
            return None
        path = os.path.join(site_root, rel.lstrip("/"))
    else:
        path = os.path.join(os.path.dirname(page_path), rel)
    path = os.path.normpath(path)
    top = os.path.normpath(os.path.abspath(top))
    if os.path.abspath(path) != top and not os.path.abspath(path).startswith(top + os.sep):
        return None              # outside the site: don't go looking there
    if rel.endswith("/") or os.path.isdir(path):
        path = os.path.join(path, "index.html")
    return path, url


def missing_file_message(path, shown):
    """"x.png doesn't exist", with a hint when only upper/lower case is different."""
    folder, name = os.path.split(path)
    hint = ""
    try:
        if os.path.isdir(folder):
            names = os.listdir(folder)[:5000]
            same = [x for x in names if x.lower() == name.lower()]
            if same:
                hint = f": the file is called '{same[0]}' (upper and lower case matter on " \
                       "websites)"
            else:
                # same kind of file, with a name that's nearly the same
                stem, ext = os.path.splitext(name)
                alike = {os.path.splitext(x)[0]: x for x in names
                         if os.path.splitext(x)[1].lower() == ext.lower()}
                guess = suggest(stem, alike, 0.75)
                if guess:
                    hint = f": did you mean '{alike[guess]}'?"
        else:
            hint = f" (there's no folder '{os.path.basename(folder)}')"
    except OSError:
        pass
    return f"'{shown}' doesn't exist{hint}"


class _PageReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []          # (tag, attrs dict, line)
        self.unknown = []       # (tag, line)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: (v or "") for k, v in attrs}, self.getpos()[0]))

    handle_startendtag = handle_starttag


def _css_classes(css):
    """Class names a stylesheet defines (in its selectors)."""
    css = re.sub(r"/\*.*?(?:\*/|\Z)", " ", css, flags=re.S)
    css = re.sub(r"\{[^{}]*\}", "{}", css)          # drop declarations (one level deep)
    css = re.sub(r"\{[^{}]*\}", "{}", css)
    return set(re.findall(r"\.(-?[_a-zA-Z][\w-]*)", css))


_file_cache = {}


def _read_small(path, limit=MAX_SIZE):
    """A local file's text (cached until it changes), or None."""
    try:
        st = os.stat(path)
        if st.st_size > limit or not os.path.isfile(path):
            return None
        key = (path, st.st_mtime_ns, st.st_size)
        if key not in _file_cache:
            if len(_file_cache) > 200:
                _file_cache.clear()
            with open(path, encoding="utf-8", errors="replace") as f:
                _file_cache[key] = f.read()
        return _file_cache[key]
    except OSError:
        return None


def html_checks(src, page_path=None, site_root=None, embedded=()):
    """Deeper checks for an HTML page. `embedded`: the (language, start, end) pieces of
    <script>/<style> code in it."""
    if len(src) > MAX_SIZE:
        return []
    r = _PageReader()
    try:
        r.feed(src)
        r.close()
    except Exception:            # noqa: BLE001  (html.parser is forgiving; just in case)
        return []
    problems = []
    told_tags = set()
    for tag, attrs, line in r.tags:
        if tag not in HTML_TAGS and "-" not in tag and tag not in told_tags:
            told_tags.add(tag)
            guess = suggest(tag, HTML_TAGS, 0.6)
            problems.append({"kind": "warning", "line": line,
                             "message": f"<{tag}> isn't an HTML tag" +
                                        (f": did you mean <{guess}>?" if guess else "")})
        if tag == "img" and "alt" not in attrs:
            problems.append({"kind": "warning", "line": line,
                             "message": "This picture has no alt text: add alt=\"what it "
                                        "shows\" (or alt=\"\" if it's only decoration), so "
                                        "screen readers can describe it"})
        if page_path:
            for (t2, attr) in URL_ATTRS:
                if t2 != tag or attr not in attrs:
                    continue
                values = [attrs[attr]]
                if attr == "srcset":
                    values = [part.strip().split(" ")[0] for part in attrs[attr].split(",")]
                for v in values:
                    target = local_target(v, page_path, site_root)
                    if target and not os.path.exists(target[0]):
                        problems.append({"kind": "warning", "line": line,
                                         "message": missing_file_message(*target)})
    # CSS and JavaScript inside the page
    css_text, css_remote = [], False
    js_known, js_pieces, handler_names = set(), [], set()
    for tag, attrs, line in r.tags:
        if tag == "link" and "stylesheet" in attrs.get("rel", "").lower():
            target = local_target(attrs.get("href", ""), page_path or "", site_root) \
                if page_path else None
            if target is None:
                css_remote = True
            else:
                text = _read_small(target[0])
                if text is not None:
                    css_text.append(text)
        if tag == "script" and attrs.get("src") and page_path:
            target = local_target(attrs["src"], page_path, site_root)
            text = _read_small(target[0]) if target else None
            if text is not None:
                js_known |= js_top_names(text)
        for k, v in attrs.items():
            if k.startswith("on") and v:
                handler_names |= {t.text for t in js_tokens(v) if t.kind == "name"}
        if "style" in attrs:
            pass
    for lang, s, e in embedded:
        if lang == "css":
            css_text.append(src[s:e])
            problems += css_checks(src, s, e)
        else:
            js_pieces.append((s, e))
            js_known |= js_top_names(src, s, e)
    for s, e in js_pieces:
        problems += js_warnings(src, s, e, known=js_known, used_elsewhere=handler_names)
    # classes that no CSS on the page defines (only when all of its CSS is here to read)
    if css_text and not css_remote:
        defined = set()
        for text in css_text:
            defined |= _css_classes(text)
        script_text = " ".join(src[s:e] for s, e in js_pieces)[:200_000]
        told, looked = set(), set()
        for tag, attrs, line in r.tags:
            for cls in attrs.get("class", "").split()[:50]:
                if cls in defined or cls in told or cls in looked or "{" in cls or "$" in cls:
                    continue
                looked.add(cls)
                if len(looked) > 300:
                    break
                if re.search(r"""['"`.]""" + re.escape(cls) + r"""['"`\s]""", script_text):
                    continue                 # used by the page's JavaScript
                told.add(cls)
                guess = suggest(cls, defined, 0.75)
                problems.append({"kind": "warning", "line": line,
                                 "message": f"No CSS on this page styles the class "
                                            f"'{cls}'" + (f": did you mean '{guess}'?"
                                                          if guess else "")})
    return problems[:MAX_PROBLEMS]


# ================================================================ CSS
_HEX = re.compile(r"#(\w*)")


def css_checks(src, start=0, end=None, page_path=None, site_root=None):
    """Misspelled properties, colors that aren't colors, and url(...) files that are
    missing, for CSS in src[start:end]."""
    end = len(src) if end is None else end
    if end - start > MAX_SIZE:
        return []
    text = src[start:end]
    # blank out comments and strings, keeping positions (and new lines)
    masked = re.sub(r"/\*.*?(?:\*/|\Z)", lambda m: re.sub(r"[^\n]", " ", m.group()),
                    text, flags=re.S)
    problems = []
    told = set()
    depth = 0
    pos = 0
    # find declarations: inside { } where the text looks like "name: value"
    for m in re.finditer(r"[{};]", masked):
        ch = m.group()
        if ch == "{":
            depth += 1
            pos = m.end()
            continue
        chunk_start = pos
        pos = m.end()
        if ch == "}":
            depth = max(0, depth - 1)
        chunk = masked[chunk_start:m.start()]
        d = re.match(r"\s*(-?-?[A-Za-z][\w-]*)\s*:(.*)", chunk, re.S)
        if not d or depth == 0 and ch != "}":
            continue
        prop = d.group(1).lower()
        value = d.group(2).strip()
        at = start + chunk_start + d.start(1)
        line = _line_of(src, at)
        if prop.startswith("--") or prop.startswith("-"):
            continue                         # custom properties and -webkit- style ones
        if ":" in value and "{" in src[start + chunk_start:start + m.start() + 1]:
            continue                         # a nested selector like a:hover
        if prop not in CSS_PROPERTIES:
            if prop not in told:
                told.add(prop)
                guess = suggest(prop, CSS_PROPERTIES, 0.7)
                problems.append({"kind": "warning", "line": line,
                                 "message": f"'{prop}' isn't a CSS property" +
                                            (f": did you mean '{guess}'?" if guess else "")})
            continue
        val = re.sub(r"\s*!important\s*$", "", value, flags=re.I).strip()
        if prop in COLOR_PROPS or prop in ("background", "border", "outline") and \
                _HEX.search(val):
            for h in _HEX.finditer(val):
                digits = h.group(1)
                if len(digits) not in (3, 4, 6, 8) or not re.fullmatch(r"[0-9a-fA-F]+", digits):
                    problems.append({"kind": "warning", "line": line,
                                     "message": f"'#{digits}' isn't a color: colors are "
                                                "# and 3 or 6 of 0-9 and a-f, like #f80 or "
                                                "#ff8800"})
            word = val.lower()
            if prop in COLOR_PROPS and re.fullmatch(r"[a-z]+", word) and \
                    word not in CSS_COLORS | CSS_WIDE | CSS_SYSTEM_COLORS:
                guess = suggest(word, CSS_COLORS, 0.7)
                problems.append({"kind": "warning", "line": line,
                                 "message": f"'{val}' isn't a color name" +
                                            (f": did you mean '{guess}'?" if guess else "")})
        if page_path and "url(" in val:
            for u in re.finditer(r"url\(\s*(['\"]?)([^'\")]+)\1\s*\)", value):
                target = local_target(u.group(2), page_path, site_root)
                if target and not os.path.exists(target[0]):
                    problems.append({"kind": "warning", "line": line,
                                     "message": missing_file_message(*target)})
    return problems[:MAX_PROBLEMS]


def js_file_neighbours(path, limit=20):
    """(names declared by the other scripts in a .js file's folder, names its pages use in
    onclick="..." and the like): pages often load several scripts that share names."""
    out, used = set(), set()
    folder = os.path.dirname(path)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out, used
    for name in names[:500]:
        if name.endswith(".js") and os.path.join(folder, name) != path and limit:
            limit -= 1
            text = _read_small(os.path.join(folder, name))
            if text:
                out |= js_top_names(text)
        elif name.endswith((".html", ".htm")) and limit:
            limit -= 1
            text = _read_small(os.path.join(folder, name))
            if text:
                for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", text, re.S | re.I):
                    out |= js_top_names(text, m.start(1), m.end(1))
                for m in re.finditer(r"\bon\w+\s*=\s*[\"']([^\"']*)", text):
                    used |= {t.text for t in js_tokens(m.group(1)) if t.kind == "name"}
    return out, used
