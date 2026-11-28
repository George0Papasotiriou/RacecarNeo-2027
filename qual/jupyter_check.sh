#!/usr/bin/env bash
# `racecar jupyter` (JupyterLab in the labs folder) starts headless and runs a kernel, and the
# course notebooks in the rc1 lab repositories execute as far as they can without a car.
. "$(dirname "$0")/common.sh"
QUAL_STEP=jupyter
PY=$(venv_py)
JUP="$NEO/racecar-venv/bin/jupyter"
st=0

say "racecar jupyter (in a new shell, in the background)"
if [ "$OS_KIND" = mac ]; then
    nohup zsh -lic 'racecar jupyter' </dev/null >"$LOGS/jupyter-server.log" 2>&1 &
else
    nohup bash -ic 'racecar jupyter' </dev/null >"$LOGS/jupyter-server.log" 2>&1 &
fi
bg=$!
info=""
for _ in $(seq 1 90); do
    info=$("$JUP" server list --json 2>/dev/null | head -n1)
    [ -n "$info" ] && break
    sleep 2
done
if [ -z "$info" ]; then
    cat "$LOGS/jupyter-server.log"
    kill "$bg" 2>/dev/null
    fail "racecar jupyter did not start a server within 3 minutes"
fi
url=$(printf '%s' "$info" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["url"])')
token=$(printf '%s' "$info" | "$PY" -c 'import json,sys; print(json.load(sys.stdin)["token"])')
root=$(printf '%s' "$info" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); print(d.get("root_dir") or d.get("notebook_dir"))')
echo "server: $url  root: $root"
labs_real=$(cd "$NEO/racecar-student/labs" && pwd -P)
root_real=$(cd "$root" && pwd -P)
if [ "$root_real" = "$labs_real" ]; then echo "[ok] server root is the labs folder"; else echo "[FAIL] server root $root is not the labs folder"; echo "::error title=check::server root $root is not the labs folder"; st=1; fi
code=$(curl -s -o /dev/null -w '%{http_code}' "${url}lab?token=$token")
if [ "$code" = 200 ]; then echo "[ok] JupyterLab page answers (HTTP 200)"; else echo "[FAIL] JupyterLab page: HTTP $code"; echo "::error title=check::JupyterLab page: HTTP $code"; st=1; fi
if curl -s "${url}api/contents?token=$token" | grep -q '"demo.py"'; then echo "[ok] the labs (demo.py) are listed"; else echo "[FAIL] labs not listed"; echo "::error title=check::labs not listed"; st=1; fi
kid=$(curl -s -X POST -H 'Content-Type: application/json' -d '{"name":"python3"}' "${url}api/kernels?token=$token" \
      | "$PY" -c 'import json,sys; print(json.load(sys.stdin).get("id",""))' 2>/dev/null)
if [ -n "$kid" ]; then
    echo "[ok] kernel python3 started ($kid)"
    sleep 3
    kstate=$(curl -s "${url}api/kernels/$kid?token=$token" | "$PY" -c 'import json,sys; print(json.load(sys.stdin).get("execution_state",""))' 2>/dev/null)
    echo "kernel state: $kstate"
    curl -s -X DELETE "${url}api/kernels/$kid?token=$token" >/dev/null
else
    echo "[FAIL] could not start a kernel"; echo "::error title=check::could not start a kernel"; st=1
fi
"$JUP" server stop "$(printf '%s' "$url" | sed -E 's#.*:([0-9]+)/.*#\1#')" >/dev/null 2>&1 || true
sleep 2; kill "$bg" 2>/dev/null; pkill -f "jupyter-lab" 2>/dev/null || true

say "course notebooks in the rc1 lab repositories"
nbs=0
for repo in prereq outreach; do
    [ -d "$SRC/$repo-labs/labs" ] || continue
    T="$WS/nb-run/$repo/racecar-student"
    rm -rf "$T"; mkdir -p "$T"
    cp -R "$SRC/$repo-labs/labs" "$T/labs"
    ln -s "$NEO/racecar-student/library" "$T/library"
    while IFS= read -r nb; do
        nbs=$((nbs + 1))
        "$PY" "$QUAL/nb_exec.py" "$nb" --report "$LOGS/notebooks.psv" --repo "$repo" --root "$T/labs" || st=1
    done < <(find "$T/labs" -name '*.ipynb' -not -path '*/.ipynb_checkpoints/*' | sort)
done
echo "notebooks found: $nbs"
if [ -f "$LOGS/notebooks.psv" ]; then
    cat "$LOGS/notebooks.psv"
    note "notebooks: $(tail -n +2 "$LOGS/notebooks.psv" | tr '\n' ' ')"
fi
exit $st
