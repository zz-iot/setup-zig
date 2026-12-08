# shellcheck shell=bash
# Sourced by the action's scripts: defines run_python, which runs a working
# Python 3 (python3, python, or the Windows `py -3` launcher).
_setup_zig_python=()
for candidate in "python3" "python" "py -3"; do
  # shellcheck disable=SC2086
  if $candidate -c 'import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)' >/dev/null 2>&1; then
    # shellcheck disable=SC2206
    _setup_zig_python=($candidate)
    break
  fi
done
if [ "${#_setup_zig_python[@]}" -eq 0 ]; then
  echo "::error::setup-zig needs Python 3.6 or later on the runner."
  exit 1
fi

run_python() {
  "${_setup_zig_python[@]}" "$@"
}
