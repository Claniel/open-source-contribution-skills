"""Put every skill's scripts folder on sys.path so tests can import them."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.join(ROOT, "skills")
for folder in [os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests")] + [os.path.join(SKILLS, n, "scripts") for n in sorted(os.listdir(SKILLS))]:
    if os.path.isdir(folder) and folder not in sys.path:
        sys.path.insert(0, folder)
