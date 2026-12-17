"""Word Count - shows how many lines, words and characters are in the file
(or in the selected text, if you've highlighted some).

Example of: a menu item with a keyboard shortcut.
"""


def setup(editor):
    def show_counts():
        selected = editor.get_selection()
        text = selected or editor.get_text()
        where = "Selection" if selected else "Whole file"
        editor.message(
            f"{where}:\n\n"
            f"{len(text.splitlines())} lines\n"
            f"{len(text.split())} words\n"
            f"{len(text)} characters"
        )

    editor.add_menu_item("Count Words", show_counts, shortcut="Ctrl+Shift+W")
