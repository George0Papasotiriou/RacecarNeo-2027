# Shared helpers for the qualification scripts. Sourced, never run. Works with the bash 3.2
# that macOS ships (no associative arrays, no mapfile).
#
# Layout inside a job (all under $GITHUB_WORKSPACE):
#   harness/          this branch
#   src/<component>/  rc1 tag checkouts (installer, library, prereq-labs, outreach-labs)
#   upstream/         local bare repositories that stand in for github.com/MITRacecarNeo/*
#   qual-logs/        everything uploaded as the job's log artifact

set -uo pipefail

QUAL=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
WS=${GITHUB_WORKSPACE:-$(pwd)}
SRC=${SRC:-$WS/src}
UP=${UP:-$WS/upstream}
LOGS=${LOGS:-$WS/qual-logs}
NEO="$HOME/racecar-neo-installer"
GH_ORG=https://github.com/MITRacecarNeo
OS_KIND=linux
[ "$(uname -s)" = Darwin ] && OS_KIND=mac
mkdir -p "$LOGS" "$UP"

say() { printf '\n=== %s\n' "$*"; }
note() { printf '::notice title=%s::%s\n' "${QUAL_STEP:-qual}" "$*"; }
fail() {
    local m="$*"
    m=${m//'%'/'%25'}; m=${m//$'\r'/}; m=${m//$'\n'/'%0A'}
    printf '::error title=%s::%s\n' "${QUAL_STEP:-qual}" "$m"; exit 1
}
# Last lines of a file, for an error message
tail_of() { tail -n "${2:-8}" "$1" 2>/dev/null | sed $'s/\x1b\[[0-9;]*m//g'; }

# Send this script's output to the step log and to $LOGS/<name>.log.
log_to() { exec > >(tee -a "$LOGS/$1.log") 2>&1; }

# A stand-in for github.com/MITRacecarNeo/<name>: a bare repository whose default branch (main)
# is the given commit, and a git rewrite so that every clone or fetch of the GitHub URL (with or
# without .git) is served from it. Students' commands and the installer's own clone lines run
# unchanged; they only receive the rc1 commits instead of whatever MIT's main has today.
# upstream_publish <name> <source repo> <commit-ish> [branch]
upstream_publish() {
    local name=$1 src=$2 rev=$3 branch=${4:-main} bare="$UP/$1" sha
    if [ ! -d "$bare" ]; then
        git init -q --bare "$bare"
        git -C "$bare" symbolic-ref HEAD refs/heads/main
        git -C "$bare" config receive.shallowUpdate true
        ln -sfn "$name" "$UP/$name.git"
        git config --global "url.file://$bare.insteadOf" "$GH_ORG/$name"
    fi
    sha=$(git -C "$src" rev-parse "$rev^{commit}") || fail "no commit $rev in $src"
    git -C "$src" push -q -f "$bare" "$sha:refs/heads/$branch" || fail "could not publish $name $rev"
    echo "upstream $name $branch = $sha"
}

upstream_forget() {
    git config --global --unset-all "url.file://$UP/$1.insteadOf" 2>/dev/null || true
}

# Publish one rc1 checkout of every component (proposal $1) as the stand-in upstream.
upstream_rc1() {
    upstream_publish racecar-neo-installer "$SRC/installer" HEAD
    upstream_publish racecar-neo-library "$SRC/library" HEAD
    upstream_publish racecar-neo-prereq-labs "$SRC/prereq-labs" HEAD
    [ -d "$SRC/outreach-labs" ] && upstream_publish racecar-neo-outreach-labs "$SRC/outreach-labs" HEAD
    return 0
}

venv_py() { echo "$NEO/racecar-venv/bin/python3"; }

# Expected Python for a proposal
want_python() { if [ "$1" = P1 ]; then echo 3.9; else echo 3.15; fi; }

# The file that pins numpy and opencv-python for a proposal, inside an install
pins_file() {
    if [ "$1" = P1 ]; then
        echo "$NEO/racecar-student/scripts/requirements.txt"
    else
        echo "$NEO/racecar-student/scripts/constraints/py$(want_python P2).txt"
    fi
}

# Run a snippet in a NEW interactive shell, as a student's new terminal would:
# Linux: a non-login one (desktop terminal) and a login one (WSL, SSH); macOS: a login zsh (Terminal).
# new_shell <script file to source>
new_shell() {
    local rc=0
    if [ "$OS_KIND" = mac ]; then
        echo "--- zsh -lic (macOS Terminal)"
        zsh -lic ". '$1'" </dev/null || { rc=1; echo "::error title=new shell::in a new login zsh (macOS Terminal)"; }
    else
        echo "--- bash -ic (new terminal window)"
        bash -ic ". '$1'" </dev/null || { rc=1; echo "::error title=new shell::in a new interactive bash (terminal window)"; }
        echo "--- bash -lic (login shell, as WSL opens it)"
        bash -lic ". '$1'" </dev/null || { rc=1; echo "::error title=new shell::in a new login bash (WSL)"; }
    fi
    return $rc
}

# Files changed since a marker, ignoring the installer's own log folder
changed_since() {
    find "$NEO" "$HOME/.bashrc" "$HOME/.zshrc" "$HOME/.profile" "$HOME/.zprofile" "$HOME/.bash_profile" \
        -path "*/racecar-student/scripts/.logs" -prune -o ! -type d -newer "$1" -print 2>/dev/null || true
}

# Answer setup.sh's two menus (operating system, curriculum) the way a student types them.
menu_answers() {
    local os=2 cur
    [ "$OS_KIND" = linux ] && os=3
    case "${1:-prereq}" in oneshot) cur=1 ;; outreach) cur=2 ;; prereq) cur=3 ;; mites) cur=4 ;; esac
    printf '%s\n%s\n' "$os" "$cur"
}

# Make the runner's account look like a new Ubuntu account for login shells: Ubuntu gives every
# user ~/.profile (which reads ~/.bashrc) and no ~/.bash_profile. A ~/.bash_profile left by the
# runner image would hide ~/.profile from login shells (WSL opens one), which no student has.
stock_ubuntu_profile() {
    [ "$OS_KIND" = linux ] || return 0
    local f
    for f in .bashrc .bash_profile .bash_login .profile; do
        [ -e "$HOME/$f" ] && echo "runner account has ~/$f ($(wc -l < "$HOME/$f" | tr -d ' ') lines)"
    done
    for f in .bash_profile .bash_login; do
        if [ -e "$HOME/$f" ] && ! grep -q bashrc "$HOME/$f"; then
            mv "$HOME/$f" "$HOME/$f.runner-image"
            note "moved the runner image's ~/$f aside (a new Ubuntu account has none; it hid ~/.profile from login shells)"
        fi
    done
    if [ ! -e "$HOME/.profile" ] && [ -f /etc/skel/.profile ]; then
        cp /etc/skel/.profile "$HOME/.profile"
        note "copied /etc/skel/.profile: a new Ubuntu account has it"
    fi
    return 0
}
