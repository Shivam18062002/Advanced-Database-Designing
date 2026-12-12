"""Run the whole pipeline in order and stop at the first failure.

Run from the project root:  python src/run_all.py
"""
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
STEPS = [
    ("Validate the supplied data (no database)", ["validate_data.py"]),
    ("Check the MongoDB connection", ["check_connection.py"]),
    ("Load documents and create indexes", ["load_data.py"]),
    ("Run the text and spatial queries", ["run_queries.py"]),
    ("Classify locations and summarize", ["classify_locations.py"]),
    ("Show query plans", ["explain_queries.py"]),
    ("Draw the boundary map (no database)", ["make_map.py"]),
]

for number, (title, args) in enumerate(STEPS, start=1):
    print(f"\n=== Step {number}/{len(STEPS)}: {title} ===")
    completed = subprocess.run([sys.executable, str(SRC / args[0]), *args[1:]])
    if completed.returncode != 0:
        sys.exit(f"Step {number} failed; fix it before continuing.")
print("\nAll steps finished. Outputs are in results/.")
