PyEditor boilerplate templates
==============================

Every .py file in this folder shows up under File > New from Template.
The file name becomes the menu name:  my_game.py  ->  "My Game".
Files starting with _ are ignored.

To make your own: copy one of these, rename it, edit it, then choose
File > New from Template > Reload Templates.

Placeholders PyEditor fills in for you:

  {{title}}    What you type when asked "What is this program called?"
  {{author}}   Your name (asked once; change it with File > Set Author Name)
  {{date}}     Today's date, like 2026-12-16
  {{year}}     This year, like 2026
  {{module}}   The title as a file-friendly name:  "My Game" -> my_game
  {{class}}    The title as a class name:          "My Game" -> MyGame
  {{cursor}}   Where the cursor starts (this marker is removed)
