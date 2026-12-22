#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
mode="${1:---all}"
case "$mode" in
    --all|--lint|--format|--types|--test|--build|--docs|--docstrings) ;;
    *) echo "Usage: bash scripts/dev_check.sh [--all|--lint|--format|--types|--test|--build|--docs|--docstrings]" >&2; exit 2 ;;
esac
if [ "$#" -gt 0 ]; then shift; fi
if [ ! -x .venv-quality/bin/python ]; then
    echo "Run bash scripts/setup_quality_env.sh first." >&2
    exit 1
fi
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1
source .venv-quality/bin/activate
expected=$(bash scripts/install_forge_ci.sh --version) || exit 1
if [[ ! -x .venv-quality/bin/forge-ci || $(python -I -c 'from importlib.metadata import version; print(version("forge-ci"))' 2>/dev/null) != "$expected" ]]; then
    bash scripts/install_forge_ci.sh || exit 1
fi
python -c 'from pathlib import Path; import sdrforge; p = Path(sdrforge.__file__).resolve(); print(p); assert p.is_relative_to(Path("src").resolve()), "Not importing checkout"' || exit 1
case "$mode" in
    --lint) exec forge-ci check -- "$@" ;;
    --format) exec forge-ci fix -- "$@" ;;
    --types) exec forge-ci types ;;
    --test) exec forge-ci test -- -q "$@" ;;
    --build) exec forge-ci build ;;
    --docstrings) exec forge-ci docs ;;
    --docs) mkdir -p build/doxygen && exec forge-ci docs-build ;;
    --all)
        rc=0
        forge-ci check -- "$@" || rc=1
        forge-ci types || rc=1
        forge-ci docs || rc=1
        exit "$rc"
        ;;
esac
