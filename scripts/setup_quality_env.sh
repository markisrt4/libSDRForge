#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
unset PYTHONPATH PYTHONHOME
export PYTHONNOUSERSITE=1
bash scripts/install_forge_ci.sh
python="$PWD/.venv-quality/bin/python"
extras="dev,quality"
if [[ -n "${TERMUX_VERSION:-}" || "${PREFIX:-}" == */com.termux/files/usr ]]; then
    extras="dev,quality-termux"
fi
"$python" -I -m forge_ci.provision --constraints requirements/quality-constraints.txt \
    --native numpy --native scipy -- --upgrade -e ".[$extras]"

if [[ "${QUALITY_SKIP_DOXYGEN:-0}" != 1 ]]; then
    if [[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 && -z "${TERMUX_VERSION:-}" && "${PREFIX:-}" != */com.termux/files/usr ]]; then
        "$python" -I -c 'from importlib.resources import files; import subprocess; subprocess.run(["bash", str(files("forge_ci_engine").joinpath("install_quality_doxygen.sh")), "."], check=True)'
    else
        echo "Skipping automatic Doxygen provisioning on this platform."
    fi
fi
