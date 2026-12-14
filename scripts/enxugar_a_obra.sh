#!/usr/bin/env bash
set -euo pipefail
obra="${1:?uso: enxugar_a_obra.sh <pasta>}"
[[ "${obra}" == */bluez-obra ]] || { echo "obra fora do lugar: ${obra}" >&2; exit 2; }
[[ -d "${obra}" ]] || exit 0
rm -rf "${obra}"
