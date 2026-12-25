#!/usr/bin/env bash
LEITOR_DO_JOGO="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py"
JOGO_ABERTO_PADRAO="${JOGO_ABERTO_PADRAO:-SteamLaunch AppId=|reaper SteamLaunch|/proton waitforexitandrun|wineserver}"
jogo_aberto() {
  case "${JOGO_ABERTO:-}" in
    1 | sim) return 0 ;;
    0 | não) return 1 ;;
  esac
  local pid arg
  for pid in $(pgrep -f "$JOGO_ABERTO_PADRAO" 2> /dev/null); do
    arg=()
    mapfile -d '' -t arg 2> /dev/null < "/proc/$pid/cmdline" || continue
    [ -n "${arg[0]:-}" ] || continue
    case "${arg[0]##*/} ${arg[1]:-}" in
      pgrep\ * | sh\ -*c | bash\ -*c | dash\ -*c | zsh\ -*c) ;;
      *) return 0 ;;
    esac
  done
  python3 -I "$LEITOR_DO_JOGO" --ha-jogo --proc "${HEFESTO_RAIZ_PROC:-/proc}" > /dev/null 2>&1 && return 0
  return 1
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  jogo_aberto
  exit $?
fi
