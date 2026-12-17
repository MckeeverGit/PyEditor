"""{{title}}

Describe what this module provides here.

Author:  {{author}}
Created: {{date}}
"""

from dataclasses import dataclass, field


@dataclass
class {{class}}:
    """One-line description of a {{class}}."""

    name: str
    items: list = field(default_factory=list)

    def add(self, item):
        {{cursor}}self.items.append(item)

    def __str__(self):
        return f"{self.name} ({len(self.items)} items)"


if __name__ == "__main__":
    # Quick test: runs only when this file is run directly, not when imported.
    thing = {{class}}("example")
    thing.add(1)
    print(thing)
