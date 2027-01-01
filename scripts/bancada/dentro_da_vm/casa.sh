#!/usr/bin/env bash
set -euo pipefail
grep -q virtme /proc/cmdline || { echo "casa.sh: fora da máquina virtual" >&2; exit 97; }
[ $# -ge 1 ] || { echo "uso: casa.sh <comando...>" >&2; exit 2; }
AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
QUEM=bancada
NUMERO=1500
LAR=/home/$QUEM

udevadm control --exit || true

rm -rf /etc/systemd/system /etc/systemd/user/*aurora* /etc/udev/rules.d /etc/modules-load.d \
    /etc/sudoers.d /usr/local/lib/hefesto-dualsense4unix \
    /etc/tmpfiles.d /run/nologin /run/hefesto* /run/udev/data
rm -f /etc/.pwd.lock /etc/gshadow /etc/passwd- /etc/group- /etc/shadow- /etc/gshadow-
: > /etc/crypttab
rm -f /etc/modprobe.d/*hefesto* /etc/modprobe.d/meow* /usr/share/polkit-1/actions/*hefesto*
rm -f /usr/lib/udev/rules.d/*input-remapper*
echo bancada > /etc/hostname
echo bancada > /proc/sys/kernel/hostname
mount -t tmpfs lar /var/lib/systemd/linger
mkdir -p /etc/systemd/system /etc/udev/rules.d /etc/modules-load.d /etc/sudoers.d /etc/tmpfiles.d /var/lib/hefesto-dualsense4unix
for pasta in /etc/polkit-1/rules.d /var/lib/hefesto-dualsense4unix; do mount -t tmpfs -o mode=755 lar "$pasta"; done

if [ "${BANCADA_NUA:-}" = 1 ]; then
    sed -i '/^hefesto:/d' /etc/group
    rm -rf /var/lib/hefesto-pipewire /etc/apt/*/hefesto-* /etc/bluetooth/main.conf.bak.hefesto* /usr/src/hefesto-* /var/lib/dkms/hefesto-* \
        /usr/share/alsa/ucm2/USB-Audio/Hefesto "/usr/share/alsa/ucm2/conf.d/USB-Audio/Sony Interactive"* \
        "/lib/modules/$(uname -r)/updates/dkms"/{hid-nintendo,hid-playstation,usb_f_hid}.ko*
    printf '[General]\n\n[Policy]\n' > /etc/bluetooth/main.conf
    depmod
fi
mkdir /tmp/boot
[ ! -f /boot/config-"$(uname -r)" ] || cp /boot/config-"$(uname -r)" /tmp/boot/
mount --bind /tmp/boot /boot

echo "$QUEM:x:$NUMERO:$NUMERO::$LAR:/bin/bash" >> /etc/passwd
echo "$QUEM:x:$NUMERO:" >> /etc/group
sed 's/:.*/:!::/' /etc/group > /etc/gshadow
echo "$QUEM:*:19000:0:99999:7:::" >> /etc/shadow
echo "$QUEM ALL=(ALL) NOPASSWD: ALL" >> /etc/sudoers
echo "@includedir /etc/sudoers.d" >> /etc/sudoers
install -d -o "$QUEM" -g "$QUEM" -m 755 "$LAR" "$LAR/.local" "$LAR/.local/bin" "$LAR/.config"
chown -R "$QUEM:$QUEM" /tmp/arvore

while read -r unidade; do
    ln -sf /dev/null "/etc/systemd/system/$unidade"
done < "$AQUI/mascaradas.txt"
cp "$AQUI"/units/* /etc/systemd/system/
cp "$AQUI/sessao-da-bancada.pam" /etc/pam.d/sessao-da-bancada
export -p | grep -E ' (HOME|BANCADA_[A-Z_]+|LANG|PYTHON[A-Z]+|PATH)=' > /tmp/ambiente-da-bancada

setsid unshare --fork --pid --mount --mount-proc --propagation shared \
    /usr/lib/systemd/systemd --system --unit=bancada.target --show-status=no --log-target=journal \
    </dev/null >/tmp/saida/systemd.txt 2>&1 &
UNSHARE=$!
for _ in $(seq 300); do
    PRIMEIRO=$(pgrep -P "$UNSHARE" || true)
    [ -z "$PRIMEIRO" ] || ! nsenter -t "$PRIMEIRO" -m -p systemctl is-active -q bancada.target 2>/dev/null || break
    kill -0 "$UNSHARE" 2>/dev/null || { echo "casa.sh: o systemd saiu" >&2; cat /tmp/saida/systemd.txt >&2; exit 70; }
    sleep 0.1
done
nsenter -t "$PRIMEIRO" -m -p systemctl is-active -q bancada.target || {
    echo "casa.sh: a casa não subiu em 30 s" >&2
    nsenter -t "$PRIMEIRO" -m -p systemctl list-jobs --no-pager >&2 || true
    nsenter -t "$PRIMEIRO" -m -p journalctl -b --no-pager | tail -60 >&2 || true
    exit 70
}
[ "${BANCADA_NUA:-}" = 1 ] || nsenter -t "$PRIMEIRO" -m -p bash "$AQUI/produto.sh" > /tmp/saida/produto.txt 2>&1 || {
    echo "casa.sh: as peças do produto não entraram" >&2; tail -30 /tmp/saida/produto.txt >&2; exit 71; }
exec nsenter -t "$PRIMEIRO" -m -p --wd=/tmp/arvore "$@"
