#!/usr/bin/env bash
# Runs INSIDE an ubuntu:20.04 container (see qualification.yml): the rc1 installer must stop on
# Ubuntu 20.04 before changing anything, as its README says ("setup.sh runs the same checks first
# and stops, with alternatives, on Ubuntu older than 22.04").
#   focal.sh P1|P2   with the installer checkout mounted at /w/src/installer
# P1 additionally documents (setup.sh / installer_common.sh) one exception: when python3.9 is
# already installed, it warns and continues instead of stopping. That is checked too.
set -uo pipefail
P=${1:?P1 or P2}
INST=/w/src/installer
st=0
pass() { echo "[ok] $*"; }
bad() { echo "[FAIL] $*"; st=1; }

. /etc/os-release; echo "container: $PRETTY_NAME"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq git sudo ca-certificates >/dev/null || { echo "apt failed"; exit 1; }
useradd -m -s /bin/bash student
echo "student ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/student
cp -R "$INST" /home/student/racecar-neo-installer
chown -R student:student /home/student/racecar-neo-installer
as_student() { su - student -c "$1"; }
SETUP='bash ~/racecar-neo-installer/racecar-student/scripts/setup.sh'
snapshot() { as_student 'cd ~ && ls -a ~ ~/racecar-neo-installer ~/racecar-neo-installer/racecar-student; cat ~/.bashrc ~/.zshrc 2>/dev/null | md5sum'; }

before=$(snapshot)

echo "--- setup.sh --check"
out=$(as_student "$SETUP --check" 2>&1); rc=$?
echo "$out"
[ $rc -ne 0 ] && pass "--check exits $rc" || bad "--check exited 0 on Ubuntu 20.04"
echo "$out" | grep -q "\[STOP\] Ubuntu 20.04 is too old for RACECAR Neo." && pass "--check prints the STOP line" || bad "no '[STOP] Ubuntu 20.04 is too old' line"
echo "$out" | grep -q "Alternatives:" && pass "--check lists alternatives" || bad "no alternatives listed"

echo "--- setup.sh (the student's command)"
if [ "$P" = P1 ]; then
    out=$(as_student "printf '3\n3\n' | $SETUP" 2>&1); rc=$?
else
    out=$(as_student "$SETUP --yes --curriculum prereq </dev/null" 2>&1); rc=$?
fi
echo "$out"
[ $rc -ne 0 ] && pass "setup.sh exits $rc" || bad "setup.sh exited 0 on Ubuntu 20.04"
echo "$out" | grep -q "is too old for RACECAR Neo" && pass "setup.sh prints the STOP line" || bad "setup.sh did not print the STOP line"
if [ "$P" = P1 ]; then
    echo "$out" | grep -q "Setup stopped before changing anything" && pass "P1 says it changed nothing" || bad "P1 did not say 'Setup stopped before changing anything'"
fi
after=$(snapshot)
# setup.sh writes its own log under racecar-student/scripts/.logs; that is the only change allowed
if [ "$before" = "$after" ]; then pass "nothing in the home folder or the installer changed"; else bad "files changed:"; diff <(echo "$before") <(echo "$after"); fi
for d in racecar-venv RacecarNeo-Simulator racecar-student/library racecar-student/labs; do
    [ -e "/home/student/racecar-neo-installer/$d" ] && bad "$d was created"
done

echo "--- with python3.9 already installed (Ubuntu 20.04 universe)"
apt-get install -y -qq python3.9 >/dev/null || { echo "could not install python3.9"; exit 1; }
out=$(as_student "$SETUP --check" 2>&1); rc=$?
echo "$out"
if [ "$P" = P1 ]; then
    [ $rc -eq 0 ] && pass "P1 --check exits 0 when python3.9 exists" || bad "P1 --check exited $rc with python3.9 installed"
    echo "$out" | grep -q "\[WARN\] Ubuntu 20.04 is older than Ubuntu 22.04, which RACECAR Neo supports. python3.9 is already installed, so setup will try to continue." \
        && pass "P1 prints the documented WARN line" || bad "P1 did not print the WARN line"
else
    [ $rc -ne 0 ] && pass "P2 still stops (exit $rc)" || bad "P2 --check exited 0"
    echo "$out" | grep -q "is too old for RACECAR Neo" && pass "P2 prints the STOP line" || bad "P2 did not print the STOP line"
fi
exit $st
