"""
Write the qualification summary (markdown) for the current workflow run.

Job conclusions come from the GitHub API (every matrix row, including rows that never got to
write anything); the per-check results come from the steps-*.json files each job uploads.
Job names have the form  "<journey> | <os> | <proposal> | <detail>".

Usage: summary.py STEPS_DIR OUT.md     (needs GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID)
"""
import glob
import json
import os
import re
import sys
import urllib.request

steps_dir, out_path = sys.argv[1], sys.argv[2]
api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")


def get(url):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


jobs, page = [], 1
while True:
    d = get(f"{api}/repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100&page={page}")
    jobs += d["jobs"]
    if len(jobs) >= d["total_count"] or not d["jobs"]:
        break
    page += 1

checks = {}
for f in glob.glob(os.path.join(steps_dir, "**", "*.json"), recursive=True):
    try:
        d = json.load(open(f))
        checks[d["job"]] = d["steps"]
    except Exception as e:  # a broken file must not hide the rest
        print(f"skipping {f}: {e}", file=sys.stderr)

ORDER = ["J1 fresh install", "J2 upgrade", "Repetition", "Ubuntu 20.04 stop", "macOS player"]
rows = []
for j in jobs:
    parts = [p.strip() for p in j["name"].split("|")]
    if len(parts) != 4:
        continue
    kind, osname, prop, detail = parts
    res = j["conclusion"] or j["status"]
    st = checks.get(j["name"], {})
    failed = [k for k, v in st.items() if v.get("outcome") == "failure"]
    ok = [k for k, v in st.items() if v.get("outcome") == "success"]
    rows.append(dict(kind=kind, os=osname, prop=prop, detail=detail, result=res, url=j["html_url"],
                     failed=failed, ok=ok))


def key(r):
    k = ORDER.index(r["kind"]) if r["kind"] in ORDER else 99
    m = re.search(r"(\d+)$", r["detail"])
    return (k, r["prop"], r["os"], int(m.group(1)) if m and r["kind"] == "Repetition" else 0, r["detail"])


rows.sort(key=key)
word = {"success": "pass", "failure": "FAIL", "skipped": "skipped", "cancelled": "cancelled"}
L = ["# RACECAR Neo 2027: Round 2 CI qualification", "",
     f"Run {run_id} (attempt {attempt}), commit `{os.environ.get('GITHUB_SHA', '')[:7]}`. "
     "Every job checked out the release-candidate tags of this repository (rc3 installers, rc1 everything else).", ""]

L += ["## Results (job x OS x proposal)", "",
      "| Journey | OS | Proposal | Detail | Result | Checks passed | Checks failed |",
      "|---|---|---|---|---|---|---|"]
for r in rows:
    if r["kind"] == "Repetition":
        continue
    L.append(f"| {r['kind']} | {r['os']} | {r['prop']} | {r['detail']} | [{word.get(r['result'], r['result'])}]({r['url']}) "
             f"| {', '.join(r['ok']) or '-'} | {', '.join(r['failed']) or '-'} |")

L += ["", "## Repetition (fresh install, ubuntu-24.04)", "",
      "| Proposal | Runs | Passed | Consecutive passes from run 1 | Failed runs |", "|---|---|---|---|---|"]
for prop in sorted({r["prop"] for r in rows if r["kind"] == "Repetition"}):
    reps = [r for r in rows if r["kind"] == "Repetition" and r["prop"] == prop]
    passed = [r for r in reps if r["result"] == "success"]
    streak = 0
    for r in reps:
        if r["result"] != "success":
            break
        streak += 1
    failed = ", ".join(f"[{r['detail']}]({r['url']})" for r in reps if r["result"] != "success") or "-"
    L.append(f"| {prop} | {len(reps)} | {len(passed)} | {streak} | {failed} |")

total = [r for r in rows if r["result"] not in ("skipped",)]
bad = [r for r in total if r["result"] != "success"]
L += ["", f"**{len(total) - len(bad)} of {len(total)} jobs passed** "
      f"({len([r for r in rows if r['result'] == 'skipped'])} skipped by design)."]
open(out_path, "w").write("\n".join(L) + "\n")
print("\n".join(L))
