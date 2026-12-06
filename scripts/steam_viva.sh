#!/usr/bin/env bash
# steam_viva.sh [--senao <comando…> | --marcar <comando…>]
#
# O dono do critério «a Steam está viva» em shell: o cliente (steamrt64/steam) ou o webhelper que
# ele pôs de pé, pelo pgrep (~10 ms, sem Python). O disable_steam_input.sh lê daqui o steam_running.
# Sozinho sai 0 com a Steam viva e 1 com a Steam fechada. Na unidade do guarda (assets/
# hefesto-steam-input-guard.service, fundo-10 de 06/12/2026):
#   --senao   com a Steam viva sai 3 («adiado», a rotina dos passos) sem subir o comando, que só
#             adiaria depois do custo de um Python; fechada, o comando roda no lugar deste script;
#   --marcar  o comando roda sempre, com HEFESTO_STEAM_VIVA=1 quando a Steam está viva (o passo 3
#             faz então só a parte dos lançadores, que não depende da Steam).

steam_viva() {
    pgrep -af 'steamrt64/steam' >/dev/null 2>&1 || pgrep -x steamwebhelper >/dev/null 2>&1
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
