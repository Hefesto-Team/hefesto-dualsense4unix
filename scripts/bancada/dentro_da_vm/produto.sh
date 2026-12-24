#!/usr/bin/env bash
set -euo pipefail
grep -q virtme /proc/cmdline || { echo "produto.sh: fora da máquina virtual" >&2; exit 97; }
QUEM=bancada
LAR=/home/$QUEM
export ROOT_DIR=/tmp/arvore SUDO_USER=$QUEM HOME=$LAR
da_pessoa() {
    runuser -u "$QUEM" -- env HOME="$LAR" XDG_RUNTIME_DIR="/run/user/$(id -u "$QUEM")" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u "$QUEM")/bus" PATH="$LAR/.local/bin:$PATH" "$@"
}

bash "$ROOT_DIR/scripts/install_udev.sh"
# shellcheck source=scripts/lib/camada_de_maquina.sh
source "$ROOT_DIR/scripts/lib/camada_de_maquina.sh"
install_broker_host
install_trava_do_radio_host
systemctl is-active hefesto-hidraw-broker.socket
udevadm settle -t 20

cat > "$LAR/.local/bin/hefesto-dualsense4unix" <<LANCADOR
#!/bin/sh
export PYTHONPATH="$PYTHONPATH" PYTHONDONTWRITEBYTECODE=1
exec /usr/bin/python3 -m hefesto_dualsense4unix "\$@"
LANCADOR
chmod 755 "$LAR/.local/bin/hefesto-dualsense4unix"
chown -R "$QUEM:$QUEM" "$LAR"

systemctl start sessao-da-bancada.service
for _ in $(seq 100); do da_pessoa systemctl --user is-active -q default.target 2>/dev/null && break; sleep 0.1; done
da_pessoa systemctl --user is-active default.target
install -D -o "$QUEM" -g "$QUEM" -m 644 "$ROOT_DIR/scripts/bancada/dentro_da_vm/computador.conf" \
    "$LAR/.config/wireplumber/wireplumber.conf.d/10-computador.conf"
chown -R "$QUEM:$QUEM" "$LAR/.config"
da_pessoa bash "$ROOT_DIR/scripts/fix_wireplumber_default_source.sh" --nunca-dorme
da_pessoa bash "$ROOT_DIR/scripts/fix_wireplumber_default_source.sh" --install || [ $? -ne 1 ]
da_pessoa hefesto-dualsense4unix daemon install-service
