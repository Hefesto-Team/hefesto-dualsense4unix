#!/usr/bin/env bash
pgrep -f "${JOGO_ABERTO:-SteamLaunch AppId=|reaper SteamLaunch|/proton waitforexitandrun|wineserver}" > /dev/null 2>&1 || exit 1
