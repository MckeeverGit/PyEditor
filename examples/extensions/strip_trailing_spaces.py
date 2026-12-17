"""Strip Trailing Spaces - removes invisible spaces at the ends of lines
every time you save.

Example of: reacting to an event (before_save).
Turn it off any time: Extensions > Strip Trailing Spaces > Enabled.
"""


def setup(editor):
    def strip(path):
        text = editor.get_text()
        cleaned = "\n".join(line.rstrip() for line in text.split("\n"))
        if cleaned != text:
            line, column = editor.cursor()
            editor.set_text(cleaned)
            editor.set_cursor(line, column)

    editor.on("before_save", strip)
