#!/usr/bin/env bash
# Journey 2: upgrade an existing student install, following the README of the target proposal.
#
#   journey2.sh old       recreate the student's existing install with the OLD installer's own
#                         setup.sh (from this repository's history), then add "lab work"
#   journey2.sh upgrade   the documented upgrade
#                         old installers (no `update.sh all`): the README's one-time git step
#                           cd racecar-neo-installer && git fetch origin main &&
#                           git checkout origin/main -- racecar-student/scripts && cd ..
#                         then: bash racecar-neo-installer/racecar-student/scripts/update.sh all
#                         P1 -> P2: update.sh all, then update.sh python (P2 README)
#   journey2.sh verify    labs byte-identical (sha256 of every file), library and scripts are the
#                         target rc1 tags, a new shell works on the expected Python and pins
#
# Environment: UPGRADE_FROM (621cb0a | 9961c37 | 49c75ec | P1), UPGRADE_TO (P1 | P2).
#
# What "upstream" serves while the OLD install is made: the old installer commit, and the library
# and prereq labs as they were on MIT's main on that installer's date. The simulator download of
# an old install is replaced by a small placeholder folder (RacecarSim_<OS>_v0-qual-placeholder):
# the 621cb0a installer clones the full simulator history (several GB), and the old simulator is
# only there to be replaced. The upgrade itself downloads the real simulator from MIT.
# Machine-wide steps that no longer work or would change the runner are neutralised while the old
# setup.sh runs, and only then: `sudo apt upgrade` (621cb0a) is skipped; on macOS python3.9 is put
# on PATH first, because Homebrew disabled python@3.9 on 2026-10-15 (a student who installed
# before that date has it).
. "$(dirname "$0")/common.sh"

FROM=${UPGRADE_FROM:?}
TO=${UPGRADE_TO:?}
STEP=${1:?usage: journey2.sh old|upgrade|verify}
QUAL_STEP="$STEP"
log_to "j2-$STEP"
export QUAL
CURR=prereq
PREREQ_OLD=09d39a43e11f267ab5f184274d1ab45fae92c787   # prereq labs: unchanged from 1 Mar 2025 to rc1's base

era() {   # installer commit -> library commit on MIT's main at that date
    case "$1" in
        621cb0a) echo "621cb0ad727acc5f851bf5e1106a64899103394c f2b66539a83acec20e210f9f2b33f30394d07836" ;;
        9961c37) echo "9961c373adae286fa09fae67585fb6187c855bdb 3a3749af85779bbc3a41d1ad51c10922b33c8167" ;;
        49c75ec) echo "49c75ec8991e4eb4077d5ddcf845b21735d8bc35 822f59f32cb301f0b9c56217b7f094f8404291ff" ;;
        *) return 1 ;;
    esac
}
tag_installer() { if [ "$1" = P1 ]; then echo rc2/installer; else echo rc2/modern-python/installer; fi; }
tag_library() { if [ "$1" = P1 ]; then echo rc1/library; else echo rc1/modern-python/library; fi; }

case "$STEP" in
old)
    say "full history of the rc1 tags (the old installer commits are their ancestors)"
    git -C "$SRC/installer" fetch -q --unshallow origin \
        +refs/tags/rc2/installer:refs/tags/rc2/installer \
        +refs/tags/rc2/modern-python/installer:refs/tags/rc2/modern-python/installer || fail "fetch installer history"
    git -C "$SRC/library" fetch -q --unshallow origin \
        +refs/tags/rc1/library:refs/tags/rc1/library \
        +refs/tags/rc1/modern-python/library:refs/tags/rc1/modern-python/library || fail "fetch library history"
    git -C "$SRC/prereq-labs" fetch -q --unshallow origin \
        +refs/tags/rc1/prereq-labs:refs/tags/rc1/prereq-labs || fail "fetch prereq-labs history"
    rm -rf "$NEO"; stock_ubuntu_profile
    if [ "$FROM" = P1 ]; then
        upstream_publish racecar-neo-installer "$SRC/installer" rc2/installer
        upstream_publish racecar-neo-library "$SRC/library" rc1/library
        upstream_publish racecar-neo-prereq-labs "$SRC/prereq-labs" rc1/prereq-labs
        cd "$HOME" && git clone -q "$GH_ORG/racecar-neo-installer.git" || fail "clone"
        say "Proposal 1 install (README steps)"
        menu_answers "$CURR" | bash "$NEO/racecar-student/scripts/setup.sh" | tee "$LOGS/old-setup.out"
        grep -Eq "All [0-9]+ checks passed" "$LOGS/old-setup.out" || fail "Proposal 1 setup.sh did not pass:
$(tail_of "$LOGS/old-setup.out" 25)"
    else
        set -- $(era "$FROM")
        upstream_publish racecar-neo-installer "$SRC/installer" "$1"
        upstream_publish racecar-neo-library "$SRC/library" "$2"
        upstream_publish racecar-neo-prereq-labs "$SRC/prereq-labs" "$PREREQ_OLD"
        # placeholder simulator
        fs="$WS/fakesim"; rm -rf "$fs"; mkdir -p "$fs"; git -C "$fs" init -q
        for b in linux mac; do
            [ $b = linux ] && d=RacecarSim_Linux_v0-qual-placeholder || d=RacecarSim_Mac_v0-qual-placeholder
            git -C "$fs" checkout -q --orphan $b
            git -C "$fs" rm -rqf . 2>/dev/null || true
            mkdir -p "$fs/$d"; echo "placeholder for an old simulator build; replaced by update.sh" > "$fs/$d/README.txt"
            git -C "$fs" add -A && git -C "$fs" -c user.name=qual -c user.email=qual@localhost commit -qm "placeholder $b"
            rm -rf "${fs:?}/$d"
            upstream_publish RacecarNeo-Simulator "$fs" $b $b
        done
        shims="$WS/shims"; mkdir -p "$shims"
        cat > "$shims/sudo" <<'EOF'
#!/bin/bash
case " $* " in *" apt upgrade "*|*" apt-get upgrade "*) echo "[qual] skipped: sudo $*"; exit 0 ;; esac
exec /usr/bin/sudo "$@"
EOF
        chmod +x "$shims/sudo"
        if [ "$OS_KIND" = mac ]; then
            uv python install 3.9 || fail "uv could not install Python 3.9"
            ln -sf "$(uv python find 3.9)" "$shims/python3.9"
            "$shims/python3.9" -V
        fi
        cd "$HOME" && git clone -q "$GH_ORG/racecar-neo-installer.git" || fail "clone"
        say "old installer $FROM: setup.sh (menus: OS, prereq)"
        menu_answers "$CURR" | env PATH="$shims:$PATH" NONINTERACTIVE=1 bash "$NEO/racecar-student/scripts/setup.sh" >"$LOGS/old-setup.out" 2>&1
        echo "old setup.sh exit status: $?"
        tail -n 60 "$LOGS/old-setup.out"
    fi
    [ -d "$NEO/racecar-student/labs" ] && [ -d "$NEO/racecar-student/library" ] && [ -x "$NEO/racecar-venv/bin/python3" ] \
        || fail "could not recreate the old install (labs, library or racecar-venv missing):
$(tail_of "$LOGS/old-setup.out" 25)"
    say "the student's lab work"
    printf '\n# my answer for part 1\nprint("hello from my lab")\n' >> "$NEO/racecar-student/labs/lab_a/lab_a.py"
    mkdir -p "$NEO/racecar-student/labs/my_work"
    printf 'notes \xce\xb1\xce\xb2\n' > "$NEO/racecar-student/labs/my_work/notes.txt"
    head -c 4096 /dev/urandom > "$NEO/racecar-student/labs/my_work/data.bin"
    python3 "$QUAL/hash_tree.py" "$NEO/racecar-student/labs" > "$WS/labs-before.sha256"
    cp "$WS/labs-before.sha256" "$LOGS/"
    wc -l < "$WS/labs-before.sha256"
    ;;
upgrade)
    upstream_publish racecar-neo-installer "$SRC/installer" "$(tag_installer "$TO")"
    upstream_publish racecar-neo-library "$SRC/library" "$(tag_library "$TO")"
    upstream_publish racecar-neo-prereq-labs "$SRC/prereq-labs" rc1/prereq-labs
    upstream_forget RacecarNeo-Simulator
    cd "$HOME" || exit 1
    if [ "$FROM" != P1 ]; then
        say "README one-time step for an update.sh without 'all'"
        (cd racecar-neo-installer && git fetch origin main && git checkout origin/main -- racecar-student/scripts && cd ..) \
            || fail "the README's git step failed"
    fi
    say "update.sh all"
    bash racecar-neo-installer/racecar-student/scripts/update.sh all </dev/null | tee "$LOGS/update-all.out"
    rc=${PIPESTATUS[0]}
    [ "$rc" -eq 0 ] || fail "update.sh all exited $rc:
$(tail_of "$LOGS/update-all.out" 25)"
    if [ "$TO" = P2 ]; then
        say "update.sh python"
        bash racecar-neo-installer/racecar-student/scripts/update.sh python </dev/null | tee "$LOGS/update-python.out"
        rc=${PIPESTATUS[0]}
        [ "$rc" -eq 0 ] || fail "update.sh python exited $rc:
$(tail_of "$LOGS/update-python.out" 25)"
    fi
    ;;
verify)
    st=0
    bad() {   # bad <message> [details file]
        local m="$1"
        [ -n "${2:-}" ] && m="$1:"$'\n'"$(head -n 30 "$2")"
        echo "[FAIL] $m"
        m=${m//'%'/'%25'}; m=${m//$'\n'/'%0A'}
        echo "::error title=verify::$m"
        st=1
    }
    if grep -Eq "All [0-9]+ checks passed" "$LOGS/update-all.out" && grep -q "Simulator and library match" "$LOGS/update-all.out"; then
        echo "[ok] update.sh all: checks passed, simulator and library match"
    else
        tail_of "$LOGS/update-all.out" 30 > "$WS/d.txt"
        bad "update.sh all did not report all checks passed and a matching simulator" "$WS/d.txt"
    fi
    python3 "$QUAL/hash_tree.py" "$NEO/racecar-student/labs" > "$WS/labs-after.sha256"
    cp "$WS/labs-after.sha256" "$LOGS/"
    if diff "$WS/labs-before.sha256" "$WS/labs-after.sha256" > "$WS/d.txt"; then
        echo "[ok] labs byte-identical ($(wc -l < "$WS/labs-after.sha256" | tr -d ' ') files)"
    else
        bad "labs changed by the upgrade" "$WS/d.txt"
    fi
    exp="$WS/expect"; rm -rf "$exp"; mkdir -p "$exp/lib" "$exp/inst"
    git -C "$SRC/library" archive "$(tag_library "$TO")" library | tar -x -C "$exp/lib"
    git -C "$SRC/installer" archive "$(tag_installer "$TO")" racecar-student/scripts | tar -x -C "$exp/inst"
    if diff -rq -x __pycache__ "$exp/lib/library" "$NEO/racecar-student/library" > "$WS/d.txt"; then
        echo "[ok] library is $(tag_library "$TO")"
    else
        bad "library is not $(tag_library "$TO")" "$WS/d.txt"
    fi
    # Local state the installer keeps on purpose: .config (+ the backup the migration makes of
    # an old one), .local_bashrc.sh, .logs
    if diff -rq -x __pycache__ -x .config -x '.config.backup_*' -x .local_bashrc.sh -x .logs \
        "$exp/inst/racecar-student/scripts" "$NEO/racecar-student/scripts" > "$WS/d.txt"; then
        echo "[ok] installer scripts are $(tag_installer "$TO")"
    else
        bad "installer scripts are not $(tag_installer "$TO")" "$WS/d.txt"
    fi
    export WANT_PY PINS
    WANT_PY=$(want_python "$TO"); PINS=$(pins_file "$TO")
    new_shell "$QUAL/in_new_shell.sh" || st=1
    [ $st -eq 0 ] || fail "upgrade from $FROM to $TO is not complete (see the errors above)"
    ;;
*) fail "unknown step $STEP" ;;
esac
