"""TODO Highlighter - makes TODO, FIXME and NOTE stand out, even inside comments.

Example of: adding your own color-coding rules.
"""


def setup(editor):
    # A color can be one "#hex" for every theme...
    editor.add_syntax_rule(r"\b(TODO|FIXME|HACK)\b",
                           {"light": "#d32f2f", "dark": "#ff6b6b"}, bold=True)
    # ...or the name of a theme color, so it matches whatever theme you use.
    editor.add_syntax_rule(r"\bNOTE\b", "decorator", bold=True)
