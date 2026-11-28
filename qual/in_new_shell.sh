# Sourced inside a NEW interactive shell (bash or zsh) by common.sh:new_shell, after the shell
# has read the student's startup files. Needs QUAL, PROPOSAL, WANT_PY and PINS in the environment.
# Exits that shell with 0 only if the racecar tool and the Python environment are there.
qual_shell_ok=0
echo "shell: ${ZSH_VERSION:+zsh $ZSH_VERSION}${BASH_VERSION:+bash $BASH_VERSION}"
case "$(type racecar 2>&1)" in
    *function*) echo "[ok] racecar is a shell function" ;;
    *) echo "[FAIL] racecar is not defined: $(type racecar 2>&1)"; echo "::error title=new shell::racecar is not defined: $(type racecar 2>&1)"; qual_shell_ok=1 ;;
esac
if racecar test 2>&1 | grep -q "successfully"; then
    echo "[ok] racecar test"
else
    echo "[FAIL] racecar test:"; racecar test 2>&1; echo "::error title=new shell::racecar test did not report success: $(racecar test 2>&1 | tr "
" " ")"; qual_shell_ok=1
fi
if racecar help 2>&1 | grep -q "open_sim"; then
    echo "[ok] racecar help lists open_sim"
else
    echo "[FAIL] racecar help does not list open_sim"; echo "::error title=new shell::racecar help does not list open_sim"; qual_shell_ok=1
fi
echo "python3 = $(command -v python3)"
(cd / && python3 "$QUAL/check_env.py" "$WANT_PY" "$PINS") || qual_shell_ok=1
exit $qual_shell_ok
