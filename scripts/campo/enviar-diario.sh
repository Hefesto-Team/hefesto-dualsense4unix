#!/usr/bin/env bash
set -u
R=$HOME/.local/state/hefesto-casa/diario-de-campo
P=${HEFESTO_ARVORE:-$HOME/Desenvolvimento/hefesto-dualsense4unix}
DKMS=${HEFESTO_RAIZ_DKMS:-/var/lib/dkms}
U=$(cat "$HOME/.local/state/hefesto-casa/diario-de-campo.url" 2>/dev/null)
[ -n "$U" ] || U=$(git -C "$P" remote get-url origin | sed -E 's#hefesto-dualsense4unix(\.git)?$#hefesto-diario-de-campo.git#')
[ -d "$R/.git" ] || { mkdir -p "$R" && git -C "$R" init -q -b main && git -C "$R" remote add origin "$U"; }
cd "$R" || exit 2
if git fetch -q origin main 2>/dev/null; then
  if git rev-parse -q --verify HEAD > /dev/null; then
    git rebase -q origin/main 2>/dev/null || git rebase --abort 2>/dev/null
  else
    git reset -q origin/main && git checkout -q -- . 2>/dev/null
  fi
fi
D=$(hostname)/$(date +%F)
mkdir -p "$D"

mascara() {
  sed -E 's/\x1b\[[0-9;]*m//g; s/([0-9A-Fa-f]{2}[:_-][0-9A-Fa-f]{2}[:_-][0-9A-Fa-f]{2}[:_-])[0-9A-Fa-f]{2}([:_-])[0-9A-Fa-f]{2}([:_-][0-9A-Fa-f]{2})/\100\200\3/g'
}

o_peso() {
  LC_ALL=C systemctl --user show 'hefesto-dualsense4unix.service' 'app-*hefesto*' \
    -p Id -p CPUUsageNSec -p MemoryCurrent -p MemoryPeak -p ActiveEnterTimestamp 2>/dev/null |
    LC_ALL=C awk -F= '
      function mb(v) { return v ~ /^[0-9]+$/ && length(v) < 19 ? sprintf("%d MB", v / 1048576) : "sem medida" }
      function dizer() {
        if (v["Id"] != "")
          printf "%s: processador %s; memória %s, pico %s; desde %s\n", v["Id"],
            v["CPUUsageNSec"] ~ /^[0-9]+$/ && length(v["CPUUsageNSec"]) < 19 ? sprintf("%.3f s", v["CPUUsageNSec"] / 1e9) : "sem medida",
            mb(v["MemoryCurrent"]), mb(v["MemoryPeak"]), v["ActiveEnterTimestamp"] != "" ? v["ActiveEnterTimestamp"] : "nunca"
        split("", v)
      }
      NF == 0 { dizer(); next }
      { v[$1] = substr($0, length($1) + 2) }
      END { dizer() }'
}

os_modulos_de_fora() {
  local modulo elo achou
  for modulo in "$DKMS"/*/; do
    achou=
    for elo in "$modulo"kernel-*; do
      [ -L "$elo" ] && achou=1 && echo "$(basename "$modulo")/$(readlink "$elo")"
    done
    [ -n "$achou" ] || echo "$(basename "$modulo"): em nenhum kernel"
  done
}

{
  echo "quando: $(date '+%d/%m/%Y %H:%M')"
  echo "kernel: $(uname -r)"
  echo "kernels instalados: $(ls /lib/modules | tr '\n' ' ')"
  echo "hefesto: $(git -C "$P" rev-parse --short=10 HEAD 2>/dev/null)"
  echo "serviço: $(systemctl --user is-active hefesto-dualsense4unix.service 2>&1)"
  echo "carga: $(cut -d' ' -f1-3 /proc/loadavg); memória livre: $(awk '/MemAvailable/{printf "%d MB", $2/1024}' /proc/meminfo)"
  echo "--- peso do serviço e da janela"
  o_peso
  echo "--- dkms"
  os_modulos_de_fora
  echo "--- módulos"
  lsmod | grep -E '^(usb_f_hid|hid_playstation|hid_nintendo|uhid|uinput|btusb|btmtk|btrtl|nvidia|libcomposite|usbip_vudc|vhci_hcd) '
  echo "--- rádios"
  for h in /sys/class/bluetooth/hci*; do
    echo "$(basename "$h") $(cat "$h/device/../idVendor" 2>/dev/null):$(cat "$h/device/../idProduct" 2>/dev/null)"
  done
  echo "--- ligações por rádio"
  for h in /sys/class/bluetooth/hci*; do echo "$(basename "$h"): $(ls -d "$h"/hci*:* 2>/dev/null | wc -l)"; done
  echo "--- jogos abertos"
  pgrep -af 'SteamLaunch AppId=' | grep -oE 'AppId=[0-9]+' | sort -u
} 2>&1 | mascara > "$D/estado.txt"
journalctl --user -u 'hefesto*' -b --no-pager -o short-iso 2>/dev/null | tail -n 30000 | mascara > "$D/servico.txt"
journalctl -k -b --no-pager -o short-iso 2>/dev/null |
  grep -iE 'bluetooth|hid|usb [0-9]|xhci|nvidia|playstation|uhid|gadget|oom|thermal' | tail -n 8000 | mascara > "$D/kernel.txt"
journalctl -u bluetooth -b --no-pager -o short-iso 2>/dev/null | tail -n 4000 | mascara > "$D/bluetooth.txt"
{ wpctl status 2>&1 | head -80; } | mascara > "$D/som.txt"
C="$D/doctor.txt"
if { [ ! -s "$C" ] || [ -n "$(find "$C" -mmin +60 2>/dev/null)" ]; } && ! bash "$P/scripts/jogo-aberto.sh" 2>/dev/null; then
  (cd "$P" && timeout 120 bash scripts/doctor.sh 2>&1) | mascara > "$C.novo" && mv "$C.novo" "$C"
fi
[ -n "$(git config user.email)" ] || {
  git config --local user.name "$(git -C "$P" config user.name)"
  git config --local user.email "$(git -C "$P" config user.email)"
}
git add -A . && git commit -q -m "registro de $(hostname) em $(date '+%d/%m %H:%M')" 2>/dev/null
timeout 60 git push -q origin main 2>&1 | tail -1
echo "diário: $(git log -1 --format='%h %s' 2>/dev/null)"
