#!/usr/bin/env bash
# Journey 1: a fresh install exactly as the proposal's README tells a student, then checks.
#
#   journey1.sh install   clone the installer from "GitHub" and run setup.sh
#                         P1: bash .../setup.sh, answering the two menus (OS, curriculum)
#                         P2: bash .../setup.sh --yes --curriculum prereq   (the one command)
#   journey1.sh shell     a NEW shell has the racecar tool; python3 is racecar-venv on the
#                         expected Python with the pinned numpy / OpenCV; racecar_core imports
#   journey1.sh rerun     running setup.sh a second time is safe and changes nothing
#                         P1: it stops with "A previous installation was detected" (README)
#                         P2: it passes all checks again (README: "Running setup.sh again is safe")
#   journey1.sh labs      every prereq and outreach template: imports, starts without a simulator,
#                         runs against the simulator double; unfilled blanks fail as documented
#   journey1.sh library   the library's own test suite, in racecar-venv
#   journey1.sh jupyter   racecar jupyter starts headless; the course notebooks' runnable cells run
#   journey1.sh display   cv.imshow and rc.display open real windows under xvfb (Linux)
#
# Environment: PROPOSAL (P1|P2); CURRICULUM (default prereq).
. "$(dirname "$0")/common.sh"

P=${PROPOSAL:?PROPOSAL must be P1 or P2}
CURR=${CURRICULUM:-prereq}
STEP=${1:?usage: journey1.sh install|shell|rerun|labs|library|jupyter|display}
QUAL_STEP="$STEP"
log_to "j1-$STEP"
export QUAL PROPOSAL
export WANT_PY; WANT_PY=$(want_python "$P")
SETUP="$NEO/racecar-student/scripts/setup.sh"

run_setup() {
    if [ "$P" = P1 ]; then
        menu_answers "$CURR" | bash "$SETUP"
    else
        bash "$SETUP" --yes --curriculum "$CURR" </dev/null
    fi
}

case "$STEP" in
install)
    if [ "$OS_KIND" = mac ]; then osname="macOS $(sw_vers -productVersion)"; else osname=$(. /etc/os-release; echo "$PRETTY_NAME"); fi
    say "Proposal $P, curriculum $CURR, $osname, $(uname -m)"
    for f in .bashrc .bash_profile .profile .zshrc .zprofile; do
        [ -e "$HOME/$f" ] && echo "startup file present: ~/$f"
    done
    if [ "$OS_KIND" = linux ] && [ ! -e "$HOME/.profile" ] && [ ! -e "$HOME/.bash_profile" ] && [ -f /etc/skel/.profile ]; then
        cp /etc/skel/.profile "$HOME/.profile"   # every Ubuntu account starts with this one
        note "runner account had no ~/.profile: copied /etc/skel/.profile, as a new Ubuntu account has"
    fi
    upstream_rc1
    rm -rf "$NEO"
    cd "$HOME" || exit 1
    say "git clone $GH_ORG/racecar-neo-installer.git"
    git clone "$GH_ORG/racecar-neo-installer.git" || fail "clone failed"
    [ "$(git -C "$NEO" rev-parse HEAD)" = "$(git -C "$SRC/installer" rev-parse HEAD)" ] || fail "cloned installer is not the rc1 commit"
    say "setup.sh --check"
    bash "$SETUP" --check || fail "setup.sh --check failed"
    say "setup.sh ($P)"
    run_setup | tee "$LOGS/setup1.out"
    rc=${PIPESTATUS[0]}
    grep -Eq "All [0-9]+ checks passed" "$LOGS/setup1.out" || fail "setup.sh did not report 'All N checks passed' (exit $rc):
$(tail_of "$LOGS/setup1.out" 25)"
    [ "$rc" -eq 0 ] || fail "setup.sh exited $rc"
    # The installed library and labs are the rc1 commits
    diff -rq -x __pycache__ "$SRC/library/library" "$NEO/racecar-student/library" || fail "installed library differs from the rc1 library tag"
    diff -rq -x __pycache__ "$SRC/$CURR-labs/labs" "$NEO/racecar-student/labs" || fail "installed labs differ from the rc1 $CURR-labs tag"
    echo "[ok] installed library and labs are the rc1 tags"
    ;;
shell)
    export PINS; PINS=$(pins_file "$P")
    new_shell "$QUAL/in_new_shell.sh" || fail "a new shell does not have a working racecar setup"
    ;;
rerun)
    touch "$WS/.marker"; sleep 2
    run_setup >"$LOGS/setup2.out" 2>&1
    rc=$?
    cat "$LOGS/setup2.out"
    if [ "$P" = P1 ]; then
        grep -q "A previous installation was detected" "$LOGS/setup2.out" || fail "second setup.sh run did not stop as documented:
$(tail_of "$LOGS/setup2.out" 15)"
        [ "$rc" -ne 0 ] || fail "second setup.sh run exited 0, the README says it stops"
    else
        grep -Eq "All [0-9]+ checks passed" "$LOGS/setup2.out" || fail "second setup.sh run did not pass its checks:
$(tail_of "$LOGS/setup2.out" 20)"
        [ "$rc" -eq 0 ] || fail "second setup.sh run exited $rc"
    fi
    changed=$(changed_since "$WS/.marker")
    if [ -n "$changed" ]; then echo "Changed by the second run:"; echo "$changed"; fail "the second setup.sh run changed files:
$changed"; fi
    echo "[ok] second run: exit $rc, nothing changed"
    ;;
labs)
    PY=$(venv_py)
    T="$WS/labs-run"; rm -rf "$T"; mkdir -p "$T"
    st=0
    for repo in prereq outreach; do
        mkdir -p "$T/$repo/racecar-student"
        if [ "$repo" = "$CURR" ]; then src="$NEO/racecar-student/labs"; else src="$SRC/$repo-labs/labs"; fi
        cp -R "$src" "$T/$repo/racecar-student/labs"
        ln -s "$NEO/racecar-student/library" "$T/$repo/racecar-student/library"
        "$PY" "$QUAL/labs_check.py" --python "$PY" --repo "$repo" --labs "$T/$repo/racecar-student/labs" \
            --expect "$QUAL/lab_expectations.psv" --out "$LOGS/labs-$repo.psv" || st=1
    done
    [ $st -eq 0 ] || fail "a lab template did not behave as documented (see labs-*.psv)"
    ;;
library)
    PY=$(venv_py)
    "$PY" -m pip install -q pytest || fail "could not install pytest into racecar-venv"
    cd "$SRC/library" || exit 1
    "$PY" -m pytest -rs tests 2>&1 | tee "$LOGS/pytest.out"
    [ "${PIPESTATUS[0]}" -eq 0 ] || fail "library tests failed:
$(tail_of "$LOGS/pytest.out" 25)"
    ;;
jupyter)
    bash "$QUAL/jupyter_check.sh" || fail "Jupyter check failed"
    ;;
display)
    bash "$QUAL/display_check.sh" || fail "display check failed"
    ;;
*) fail "unknown step $STEP" ;;
esac
