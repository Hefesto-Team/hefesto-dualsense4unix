#!/usr/bin/env bash
JOGO_ABERTO_PADRAO="${JOGO_ABERTO_PADRAO:-SteamLaunch AppId=|reaper SteamLaunch|/proton waitforexitandrun|wineserver}"
jogo_aberto() {
  case "${JOGO_ABERTO:-}" in
    1 | sim) return 0 ;;
    0 | não) return 1 ;;
  esac
  pgrep -f "$JOGO_ABERTO_PADRAO" > /dev/null 2>&1
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  jogo_aberto
  exit $?
fi
