#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ASSETS="$HERE/assets"
# shellcheck source=scripts/lib/recibo_do_install.sh
source "$HERE/scripts/lib/recibo_do_install.sh"

DISABLE_USB_AUDIO=0

ABRIR_O_NO=0

uso() {
    cat <<'FIM'
Uso: scripts/install_udev.sh [opções]

Instala as regras udev + o modules-load do uinput (caminho source). Requer
sudo. Idempotente: reexecutar é seguro.

Opções:
  --disable-usb-audio   instala também a regra 75 (opt-in): desliga o áudio USB
                        do DualSense inteiro — sem microfone NEM fone do jack
  --no-fechar-o-no      OPT-OUT: o hidraw do DualSense físico volta a nascer
                        ABERTO para a sessão. Por default ele nasce 0600 root e
                        quem o abre é o broker, sob pedido — é o que impede a
                        Steam de pegá-lo no instante da conexão pelo rádio. Se
                        usar aqui, use também no ./install.sh: o broker precisa
                        ser renderizado sabendo disso. Sem o broker de pé
                        (o socket ativo no systemd), a regra vai ABERTA
                        mesmo sem a opção: fechá-la sem quem a abra
                        travaria o controle
  --help, -h            mostra esta ajuda e sai

Nada é instalado enquanto esta ajuda estiver sendo exibida.
FIM
}

for arg in "$@"; do
    case "$arg" in
        --disable-usb-audio) DISABLE_USB_AUDIO=1 ;;
        --no-fechar-o-no)    ABRIR_O_NO=1 ;;
        --help|-h)           uso; exit 0 ;;
        *)
            echo "argumento desconhecido: $arg" >&2
            echo "nada foi instalado. Use --help para ver as opções." >&2
            exit 2
            ;;
    esac
done

if [[ "$ABRIR_O_NO" -eq 0 ]] && ! systemctl is-active --quiet hefesto-hidraw-broker.socket 2>/dev/null; then
    ABRIR_O_NO=1
    echo "o broker ainda não está de pé: a regra do nó do DualSense vai ABERTA; o ./install.sh a fecha quando ele subir"
fi

for f in \
    "$ASSETS/73-hefesto-ps5-controller.rules" \
    "$ASSETS/71-uhid.rules" \
    "$ASSETS/71-uinput.rules" \
    "$ASSETS/72-ps5-controller-autosuspend.rules" \
    "$ASSETS/72-hefesto-touchpad-motion-uaccess.rules" \
    "$ASSETS/76-dualsense-touchpad-libinput-ignore.rules" \
    "$ASSETS/77-dualsense-leds.rules" \
    "$ASSETS/78-dualsense-motion-not-joystick.rules" \
    "$ASSETS/79-external-controller-leds.rules" \
    "$ASSETS/80-motion-joydev-hide.rules" \
    "$ASSETS/81-hefesto-usb-power.rules" \
    "$ASSETS/81-hefesto-usb-host-power.rules" \
    "$ASSETS/82-nintendo-pro-nosniff.rules" \
    "$ASSETS/83-hefesto-bond-snapshot.rules" \
    "$ASSETS/84-nintendo-pro-variant.rules" \
    "$ASSETS/85-hefesto-o-cabo-assume.rules" \
    "$ASSETS/hefesto-dualsense4unix.conf" \
    "$HERE/scripts/bt_nosniff_now.sh" \
    "$HERE/scripts/bt_bonds_snapshot.sh" \
    "$HERE/scripts/regra_do_no_aberta.sh" \
    "$ASSETS/systemd/hefesto-bt-bonds-snapshot.service" \
; do
    [[ -f "$f" ]] || { echo "ERRO: asset ausente: $f" >&2; exit 1; }
done

criar_as_regras_e_os_alvos() {
    local regra
    cria_arquivo sudo "$1" /etc/udev/rules.d/73-hefesto-ps5-controller.rules 644 || return 1
    cria_arquivo sudo "$2" /etc/udev/rules.d/72-hefesto-touchpad-motion-uaccess.rules 644 || return 1
    for regra in \
        71-uinput.rules \
        71-uhid.rules \
        72-ps5-controller-autosuspend.rules \
        76-dualsense-touchpad-libinput-ignore.rules \
        77-dualsense-leds.rules \
        78-dualsense-motion-not-joystick.rules \
        79-external-controller-leds.rules \
        80-motion-joydev-hide.rules \
        81-hefesto-usb-power.rules \
        81-hefesto-usb-host-power.rules \
        82-nintendo-pro-nosniff.rules \
        83-hefesto-bond-snapshot.rules \
        84-nintendo-pro-variant.rules \
        85-hefesto-o-cabo-assume.rules \
    ; do
        cria_arquivo sudo "$ASSETS/$regra" "/etc/udev/rules.d/$regra" 644 || return 1
    done
    if [[ "${DISABLE_USB_AUDIO}" -eq 1 ]]; then
        cria_arquivo sudo "$ASSETS/75-ps5-controller-disable-usb-audio.rules" \
            /etc/udev/rules.d/75-ps5-controller-disable-usb-audio.rules 644 || return 1
    fi
    cria_arquivo sudo "$HERE/scripts/bt_nosniff_now.sh" \
        /usr/local/lib/hefesto-dualsense4unix/bt_nosniff_now.sh 755 || return 1
    cria_arquivo sudo "$HERE/scripts/bt_bonds_snapshot.sh" \
        /usr/local/lib/hefesto-dualsense4unix/bt_bonds_snapshot.sh 755 || return 1
    cria_arquivo sudo "$ASSETS/systemd/hefesto-bt-bonds-snapshot.service" \
        /etc/systemd/system/hefesto-bt-bonds-snapshot.service 644 || return 1
    cria_pasta sudo /var/lib/hefesto-dualsense4unix/bt-bonds 700 || return 1
    cria_arquivo sudo "$ASSETS/hefesto-dualsense4unix.conf" \
        /etc/modules-load.d/hefesto-dualsense4unix.conf 644
}

if [[ "${DRY_RUN:-0}" -eq 1 ]]; then
    criar_as_regras_e_os_alvos "$ASSETS/73-hefesto-ps5-controller.rules" \
        "$ASSETS/72-hefesto-touchpad-motion-uaccess.rules"
    exit 0
fi

echo "[0/3] grupo dedicado 'hefesto' (a trava do rádio, o diário do rádio e a ponte do Bluetooth)..."
sudo groupadd -f -r hefesto
_HEFESTO_USER="${SUDO_USER:-$(id -un)}"
if [[ "${_HEFESTO_USER}" != "root" ]]; then
    if id -nG -- "${_HEFESTO_USER}" | tr ' ' '\n' | grep -qx hefesto; then
        echo "  ${_HEFESTO_USER} já pertence ao grupo hefesto"
    else
        sudo usermod -aG hefesto "${_HEFESTO_USER}"
        echo "  ${_HEFESTO_USER} adicionada ao grupo hefesto (vale a partir do PRÓXIMO login)"
    fi
else
    echo "  aviso: usuário da sessão resolveu root — adicione manualmente: sudo usermod -aG hefesto SEU_USUARIO"
fi

echo "[1/3] copiando as udev rules para /etc/udev/rules.d/, os alvos do RUN+= das regras 82 e 83 e o modules-load..."
_regra_73="$ASSETS/73-hefesto-ps5-controller.rules"
_regra_72="$ASSETS/72-hefesto-touchpad-motion-uaccess.rules"
_abertas=""
if [[ "$ABRIR_O_NO" -eq 1 ]]; then
    _abertas="$(mktemp -d)"
    if ! bash "$HERE/scripts/regra_do_no_aberta.sh" "$_regra_73" "$_abertas/73" \
            || ! bash "$HERE/scripts/regra_do_no_aberta.sh" "$_regra_72" "$_abertas/72"; then
        rm -rf "$_abertas"
        echo "ERRO: a regra aberta não conseguiu reabrir todas as linhas do asset." >&2
        echo "nenhuma regra foi instalada. Confira as regras 72 e 73 em assets/." >&2
        exit 1
    fi
    _regra_73="$_abertas/73" _regra_72="$_abertas/72"
    echo "  AVISO: o hidraw do DualSense nasce ABERTO; a Steam pode pegá-lo antes do broker"
fi
_criou=0
criar_as_regras_e_os_alvos "$_regra_73" "$_regra_72" || _criou=1
[[ -z "$_abertas" ]] || rm -rf "$_abertas"
if [[ "$_criou" -ne 0 ]]; then
    echo "ERRO: as udev rules não foram gravadas por inteiro." >&2
    exit 1
fi
echo "  /dev/uinput e /dev/uhid: só a ACL de quem está na frente (o grupo hefesto deixou de abri-los; o nó que ainda mostrar o grupo o perde no próximo boot)"
sudo rm -f /etc/udev/rules.d/70-ps5-controller.rules
sudo rm -f /etc/udev/rules.d/73-ps5-controller-hotplug.rules \
           /etc/udev/rules.d/74-ps5-controller-hotplug-bt.rules 2>/dev/null || true
if [[ "${DISABLE_USB_AUDIO}" -eq 1 ]]; then
    echo "  (opt-in) 75-...-disable-usb-audio instalada (DualSense pure-HID)"
elif [[ -e /etc/udev/rules.d/75-ps5-controller-disable-usb-audio.rules ]]; then
    echo "  75-...-disable-usb-audio já presente (mantido)"
fi

echo "[2/3] relendo as unidades do systemd..."
if command -v systemctl >/dev/null 2>&1; then
    sudo systemctl daemon-reload >/dev/null 2>&1 || true
fi

echo "[3/3] carregando uinput + uhid + reload udev + trigger..."
sudo modprobe uinput 2>/dev/null || echo "  aviso: modprobe uinput falhou (kernel sem suporte CONFIG_INPUT_UINPUT?)"
sudo modprobe uhid 2>/dev/null || echo "  aviso: modprobe uhid falhou (kernel sem CONFIG_UHID?)"
sudo udevadm control --reload-rules
sudo env "HEFESTO_RAIZ_PROC=${HEFESTO_RAIZ_PROC:-/proc}" bash "$HERE/scripts/disparo_do_udev.sh"

cat <<'EOF'

Instalação concluída.
  - Desconecte e reconecte o DualSense (USB) ou reemparelhe (BT).
  - Para conferir permissão: ls -l /dev/hidraw*
  - Para conferir uinput:    ls -l /dev/uinput

Se estiver em distro sem systemd-logind (Alpine/Void/Gentoo OpenRC):
este setup não funciona. Ver docs/usage/instalacao.md.

EOF
