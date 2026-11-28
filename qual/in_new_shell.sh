# Sourced inside a NEW interactive shell (bash or zsh) by common.sh:new_shell, after the shell
# has read the student's startup files. Needs QUAL, WANT_PY and PINS in the environment.
# Exits that shell with 0 only if the racecar tool and the Python environment are there.
qual_shell_ok=0
qual_bad() { echo "[FAIL] $1"; echo "::error title=new shell::$1"; qual_shell_ok=1; }
echo "shell: ${ZSH_VERSION:+zsh $ZSH_VERSION}${BASH_VERSION:+bash $BASH_VERSION}"
case "$(type racecar 2>&1)" in
    *function*) echo "[ok] racecar is a shell function" ;;
    *) qual_bad "racecar is not defined: $(type racecar 2>&1)" ;;
esac
if racecar test 2>&1 | grep -q "successfully"; then
    echo "[ok] racecar test"
else
    qual_bad "racecar test did not report success: $(racecar test 2>&1 | tr '\n' ' ')"
fi
if racecar help 2>&1 | grep -q "open_sim"; then
    echo "[ok] racecar help lists open_sim"
else
    qual_bad "racecar help does not list open_sim"
fi
echo "python3 = $(command -v python3)"
(cd / && python3 "$QUAL/check_env.py" "$WANT_PY" "$PINS") || qual_shell_ok=1
exit $qual_shell_ok
