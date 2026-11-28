"""Print `sha256  path` for every file under a folder (sorted; symlinks by their target text).
Used to prove a student's labs folder is byte-identical before and after an upgrade."""
import hashlib
import os
import sys

root = sys.argv[1]
rows = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames.sort()
    for name in filenames:
        p = os.path.join(dirpath, name)
        rel = os.path.relpath(p, root)
        if os.path.islink(p):
            rows.append(("link:" + os.readlink(p), rel))
            continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        rows.append((h.hexdigest(), rel))
for digest, rel in sorted(rows, key=lambda r: r[1]):
    print(f"{digest}  {rel}")
print(f"# {len(rows)} files", file=sys.stderr)
