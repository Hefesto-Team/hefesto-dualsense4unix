#!/usr/bin/env bash
steam_viva() {
    pgrep -u "$(id -u)" -af 'steamrt64/steam' >/dev/null 2>&1 || pgrep -u "$(id -u)" -x steamwebhelper >/dev/null 2>&1
}

[[ "${BASH_SOURCE[0]}" == "$0" ]] || return 0

case "${1:-}" in
    --senao)
        shift
        steam_viva && exit 3
        exec "$@"
        ;;
    --marcar)
        shift
        if steam_viva; then
            export HEFESTO_STEAM_VIVA=1
        else
            unset HEFESTO_STEAM_VIVA
        fi
        exec "$@"
        ;;
    "")
        steam_viva
        ;;
    *)
        echo "uso: steam_viva.sh [--senao <comando…> | --marcar <comando…>]" >&2
        exit 2
        ;;
esac
