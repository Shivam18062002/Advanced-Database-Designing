"""Print results and save the same text to the results/ folder."""
from datetime import datetime, timezone

from .config import RESULTS_DIR


class Report:
    def __init__(self, file_name):
        self.path = RESULTS_DIR / file_name
        self.lines = []

    def line(self, text=""):
        print(text)
        self.lines.append(str(text))

    def heading(self, text):
        self.line()
        self.line(text)
        self.line("-" * len(text))

    def save(self):
        RESULTS_DIR.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        self.path.write_text(f"Generated {stamp}\n" + "\n".join(self.lines) + "\n", encoding="utf-8")
        print(f"\nSaved {self.path.relative_to(RESULTS_DIR.parent)}")
