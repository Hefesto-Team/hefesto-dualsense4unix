#!/usr/bin/env bash
set -euo pipefail
COMO=()
[ "$(id -u)" -eq 0 ] || COMO=(sudo)
export DEBIAN_FRONTEND=noninteractive
PACOTES=(
    libhidapi-dev libhidapi-hidraw0 libudev-dev libxi-dev
    bubblewrap librsvg2-common librsvg2-bin libopus0 shellcheck
    xvfb dbus-x11
)
if [ "${1:-}" = "--completo" ]; then
    PACOTES+=(
        git ca-certificates build-essential pkg-config python3 python3-dev python3-venv python3-pip
        python3-gi libgirepository1.0-dev libcairo2-dev xdotool imagemagick xauth
    )
fi
"${COMO[@]}" apt-get update -qq
"${COMO[@]}" apt-get install -y -qq --no-install-recommends "${PACOTES[@]}"
"${COMO[@]}" sysctl -w kernel.apparmor_restrict_unprivileged_userns=0 > /dev/null 2>&1 || true
