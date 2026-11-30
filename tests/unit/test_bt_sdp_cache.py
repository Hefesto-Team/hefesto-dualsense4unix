"""SDP-CACHE-01 — cache SDP do perfil HID é CRÍTICO, não descartável."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = REPO_ROOT / "scripts" / "bt_bonds_snapshot.sh"
RESTORE = REPO_ROOT / "scripts" / "bt_bonds_restore.sh"
WATCHDOG = REPO_ROOT / "scripts" / "bt_health_watchdog.sh"
DOCTOR = REPO_ROOT / "scripts" / "doctor.sh"

ADAPTER = "AA:BB:CC:00:00:01"
HID_UUID = "00001124-0000-1000-8000-00805f9b34fb"

INFO_HID = f"""[General]
Name=DualSense Wireless Controller
Class=0x002508
Trusted=true
Services={HID_UUID};00001200-0000-1000-8000-00805f9b34fb;

[LinkKey]
Type=4
PINLength=0
"""

CACHE_SAO = """[General]
Name=DualSense Wireless Controller

[ServiceRecords]
0x00010001=36024A0900000A000100010900013503191124090004350D3506190100090011
"""

CACHE_ENVENENADO = """[General]
Name=DualSense Wireless Controller
"""


def _arvore_bluez(raiz: Path, devices: dict[str, str | None]) -> Path:
    """Monta uma árvore /var/lib/bluetooth de mentira."""
    adp = raiz / ADAPTER
    (adp / "cache").mkdir(parents=True)
    (adp / "settings").write_text("[General]\nDiscoverable=false\n", encoding="utf-8")
    for mac, cache in devices.items():
        (adp / mac).mkdir()
        (adp / mac / "info").write_text(INFO_HID, encoding="utf-8")
        if cache is not None:
            (adp / "cache" / mac).write_text(cache, encoding="utf-8")
    return adp


def _roda(
    script: Path, src: Path, *args: str, **extra: str
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HEFESTO_BT_SRC": str(src), **extra}
    return subprocess.run(
        ["bash", str(script), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


class TestSnapshotPreservaOCacheSDP:
    """O snapshot precisa levar o registro SDP junto — sem ele, restaurar um"""

    def test_cache_de_device_com_bond_entra_no_snapshot(self, tmp_path: Path) -> None:
        src = tmp_path / "bluetooth"
        src.mkdir()
        mac = "AA:BB:CC:00:00:11"
        _arvore_bluez(src, {mac: CACHE_SAO})
        dst = tmp_path / "snap"

        proc = _roda(SNAPSHOT, src, "--quiet", HEFESTO_BT_SNAP_ROOT=str(dst))
        assert proc.returncode == 0, proc.stderr

        snaps = sorted(p for p in dst.iterdir() if p.is_dir())
        assert snaps, f"nenhum snapshot criado (stdout={proc.stdout!r})"
        copiado = snaps[-1] / ADAPTER / "cache" / mac
        assert copiado.exists(), (
            "o cache SDP do device com bond NÃO foi para o snapshot — "
            "restaurar este bond produziria um controle zumbi"
        )
        assert "[ServiceRecords]" in copiado.read_text(encoding="utf-8")
        assert (snaps[-1] / ADAPTER / mac / "info").exists()

    def test_cache_de_device_sem_bond_fica_de_fora(self, tmp_path: Path) -> None:
        """O que era grande e de fato descartável — dezenas de MACs vistos só em"""
        src = tmp_path / "bluetooth"
        src.mkdir()
        com_bond = "AA:BB:CC:00:00:11"
        adp = _arvore_bluez(src, {com_bond: CACHE_SAO})
        so_scan = "AA:BB:CC:00:00:99"
        (adp / "cache" / so_scan).write_text("[General]\nName=Fone\n", encoding="utf-8")
        dst = tmp_path / "snap"

        proc = _roda(SNAPSHOT, src, "--quiet", HEFESTO_BT_SNAP_ROOT=str(dst))
        assert proc.returncode == 0, proc.stderr

        snap = sorted(p for p in dst.iterdir() if p.is_dir())[-1]
        assert (snap / ADAPTER / "cache" / com_bond).exists()
        assert not (snap / ADAPTER / "cache" / so_scan).exists(), (
            "cache de MAC sem bond não deve inchar o snapshot"
        )

    def test_mudanca_so_no_cache_gera_snapshot_novo(self, tmp_path: Path) -> None:
        """SNAPSHOT-SIG-COBRE-TUDO-01 — o dedup precisa enxergar o cache."""
        src = tmp_path / "bluetooth"
        src.mkdir()
        mac = "AA:BB:CC:00:00:11"
        adp = _arvore_bluez(src, {mac: CACHE_SAO})
        dst = tmp_path / "snap"

        assert _roda(SNAPSHOT, src, "--quiet", HEFESTO_BT_SNAP_ROOT=str(dst)).returncode == 0
        primeiro = sorted(p for p in dst.iterdir() if p.is_dir())
        assert len(primeiro) == 1

        assert _roda(SNAPSHOT, src, "--quiet", HEFESTO_BT_SNAP_ROOT=str(dst)).returncode == 0
        assert len(sorted(p for p in dst.iterdir() if p.is_dir())) == 1, (
            "estado idêntico não pode gerar snapshot novo"
        )

        (adp / "cache" / mac).write_text(
            CACHE_SAO + "0x00010002=3600FF0900\n", encoding="utf-8"
        )
        assert _roda(SNAPSHOT, src, "--quiet", HEFESTO_BT_SNAP_ROOT=str(dst)).returncode == 0
        depois = sorted(p for p in dst.iterdir() if p.is_dir())
        assert len(depois) == 2, (
            "mudança só no cache SDP TEM de gerar snapshot — senão o registro "
            "novo nunca é preservado e o restore devolve um controle zumbi"
        )
        assert "0x00010002" in (depois[-1] / ADAPTER / "cache" / mac).read_text(
            encoding="utf-8"
        )

    def test_invariante_de_nunca_fotografar_vazio_segue_de_pe(
        self, tmp_path: Path
    ) -> None:
        """A inclusão do cache não pode ter afrouxado a regra que protege o"""
        src = tmp_path / "bluetooth"
        (src / ADAPTER / "cache").mkdir(parents=True)
        (src / ADAPTER / "cache" / "AA:BB:CC:00:00:11").write_text(
            CACHE_SAO, encoding="utf-8"
        )
        dst = tmp_path / "snap"

        proc = _roda(SNAPSHOT, src, "--quiet", HEFESTO_BT_SNAP_ROOT=str(dst))
        assert proc.returncode == 0
        assert not dst.exists() or not [p for p in dst.iterdir() if p.is_dir()], (
            "cache sem nenhum bond não pode virar snapshot"
        )


class TestRestoreNaoPropagaCacheEnvenenado:
    def test_restore_recusa_entrada_sem_service_records(self) -> None:
        """Restaurar um cache podre por cima de um bom recriaria o zumbi — o"""
        text = RESTORE.read_text(encoding="utf-8")
        assert "[ServiceRecords]" in text, (
            "o restore precisa inspecionar a seção antes de copiar"
        )
        assert "não restaurado" in text


class TestWatchdogCuraOZumbi:
    """Vigia 3: curar sem destruir nada."""

    def test_nao_apaga_o_cache_nem_o_bond(self, tmp_path: Path) -> None:
        src = tmp_path / "bluetooth"
        src.mkdir()
        podre = "AA:BB:CC:00:00:11"
        sao = "AA:BB:CC:00:00:22"
        adp = _arvore_bluez(src, {podre: CACHE_ENVENENADO, sao: CACHE_SAO})

        proc = _roda(
            WATCHDOG,
            src,
            "--sdp-cache-only",
            HEFESTO_HIDRAW_ROOT=str(tmp_path / "hidraw-vazio"),
            HEFESTO_BT_STAMP_DIR=str(tmp_path / "stamps"),
        )
        assert proc.returncode == 0, proc.stderr

        assert (adp / "cache" / podre).exists(), (
            "a vigia NÃO pode apagar o cache: o browse bem-sucedido reescreve o "
            "arquivo, e apagá-lo destruiria o registro recém-obtido"
        )
        assert (adp / "cache" / sao).exists(), "cache íntegro é intocável"
        for mac in (podre, sao):
            assert (adp / mac / "info").exists(), (
                "a cura não pode destruir o bond (LinkKey) — o ponto é "
                "justamente não precisar re-parear"
            )

    def test_documenta_as_duas_causas_e_nao_manda_reparear(self) -> None:
        text = WATCHDOG.read_text(encoding="utf-8")
        assert "ServiceRecords" in text
        vigia3 = text.split("vigia_sdp_cache() {", 1)[1].split("\n}\n", 1)[0]
        assert "Connect" in vigia3, "a cura é Connect() iniciado pelo host"
        assert "rm -f" not in vigia3, (
            "apagar o cache aqui destrói o registro que o browse acabou de gravar"
        )
        assert "Disconnect" not in vigia3, (
            "derrubar o link transforma cura automática em intervenção manual "
            "(o DualSense dorme e só o PS o acorda)"
        )
        assert "00001124" in vigia3, "só device de perfil HID deve ser tocado"
        assert "sdptool browse" in vigia3, (
            "a vigia precisa distinguir 'direção da conexão' de 'device travado' "
            "antes de prescrever qualquer coisa"
        )
        assert "reset de hardware" in vigia3
        codigo = "\n".join(
            linha
            for linha in vigia3.splitlines()
            if not linha.lstrip().startswith("#")
        )
        assert "hci0" not in codigo, (
            "o path D-Bus tem de sair da árvore real (_dbus_device_paths), "
            "não de um adaptador concatenado"
        )
        assert "_dbus_device_paths" in codigo


class TestDoctorNomeiaACausa:
    def test_check_registrado_e_prescricao_correta(self) -> None:
        text = DOCTOR.read_text(encoding="utf-8")
        assert "check_bt_sdp_cache_envenenado" in text
        assert text.count("check_bt_sdp_cache_envenenado") >= 2
        sintoma = text.split("check_bt_connected_sem_hidraw()", 1)[1].split("\n}", 1)[0]
        assert "ANTES de desparear" in sintoma, (
            "o check do sintoma deve apontar para a causa antes de sugerir "
            "destruir o bond"
        )


ADAPTER_B = "AA:BB:CC:00:00:02"
CONTROLE = "AA:BB:CC:00:00:0A"
OBJ_A = f"/org/bluez/hci0/dev_{CONTROLE.replace(':', '_')}"
OBJ_B = f"/org/bluez/hci1/dev_{CONTROLE.replace(':', '_')}"
FRASE_DO_RESET = "reset de hardware"
CLASSE_DE_CONTROLE = "u 9480"


def _executavel(caminho: Path, corpo: str) -> None:
    caminho.write_text("#!/usr/bin/env bash\n" + corpo, encoding="utf-8")
    caminho.chmod(0o755)


def _dois_adaptadores_de_mentira(
    tmp_path: Path,
    *,
    conectado_em: str,
    cache_b: str | None = None,
    bonded_em_b: bool = True,
    endereco_de_b: bool = True,
    grava_o_cache_de_b: bool = False,
    invertido: bool = False,
) -> tuple[dict[str, str], Path, Path]:
    """O mesmo controle pareado em dois adaptadores forjados, sob um ``busctl`` de mentira."""
    src = tmp_path / "bluetooth"
    src.mkdir()
    adp_a = _arvore_bluez(src, {CONTROLE: CACHE_SAO})
    assert adp_a.name == ADAPTER
    adp_b = src / ADAPTER_B
    (adp_b / "cache").mkdir(parents=True)
    (adp_b / CONTROLE).mkdir()
    (adp_b / CONTROLE / "info").write_text(INFO_HID, encoding="utf-8")
    if cache_b is not None:
        (adp_b / "cache" / CONTROLE).write_text(cache_b, encoding="utf-8")

    mentira = tmp_path / "mentira"
    bin_ = mentira / "bin"
    bin_.mkdir(parents=True)
    (mentira / "chamadas").write_text("", encoding="utf-8")
    (mentira / "arvore").write_text(f"{OBJ_A}\n{OBJ_B}\n", encoding="utf-8")

    def prop(caminho: str, nome: str, valor: str) -> None:
        pasta = mentira / "props" / caminho.replace("/", "_")
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / nome).write_text(valor + "\n", encoding="utf-8")

    for hci, obj in (("hci0", OBJ_A), ("hci1", OBJ_B)):
        prop(obj, "Connected", "b true" if hci == conectado_em else "b false")
        prop(obj, "Paired", "b true")
        prop(obj, "Bonded", "b false" if (hci == "hci1" and not bonded_em_b) else "b true")
        prop(obj, "Trusted", "b true")
        prop(obj, "Class", CLASSE_DE_CONTROLE)
    do_hci0, do_hci1 = (ADAPTER_B, ADAPTER) if invertido else (ADAPTER, ADAPTER_B)
    prop("/org/bluez/hci0", "Address", f's "{do_hci0}"')
    if endereco_de_b:
        prop("/org/bluez/hci1", "Address", f's "{do_hci1}"')

    alvo_do_cache = adp_b / "cache" / CONTROLE
    grava = (
        f'cp "{mentira}/cache-novo" "{alvo_do_cache}"\n' if grava_o_cache_de_b else ""
    )
    (mentira / "cache-novo").write_text(CACHE_SAO, encoding="utf-8")
    _executavel(
        bin_ / "busctl",
        f'''M="{mentira}"
case "$1" in
    status) exit 0 ;;
    tree) cat "$M/arvore" ;;
    get-property)
        k="${{3//\\//_}}"
        [[ -f "$M/props/$k/$5" ]] && cat "$M/props/$k/$5" || exit 1 ;;
    call)
        printf 'call %s\\n' "$3" >>"$M/chamadas"
        {grava}exit 0 ;;
    *) printf 'busctl %s\\n' "$*" >>"$M/chamadas" ;;
esac
''',
    )
    _executavel(
        bin_ / "bluetoothctl",
        f'''while IFS= read -r l; do printf 'btctl %s\\n' "$l" >>"{mentira}/chamadas"; done\n''',
    )
    _executavel(bin_ / "sleep", "exit 0\n")
    _executavel(bin_ / "sdptool", "exit 1\n")
    _executavel(bin_ / "logger", "exit 0\n")
    _executavel(bin_ / "journalctl", "exit 0\n")
    _executavel(
        bin_ / "systemctl",
        'case "$1" in\n    is-active) exit 0 ;;\n    *) exit 0 ;;\nesac\n',
    )
    vazio = tmp_path / "vazio"
    for nome in ("hid", "usb", "sys", "lib", "hdrv", "udrv", "rebind"):
        (vazio / nome).mkdir(parents=True)
    env = {
        **os.environ,
        "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}",
        "HEFESTO_BT_SRC": str(src),
        "HEFESTO_HIDRAW_ROOT": str(vazio / "hid"),
        "HEFESTO_BT_STAMP_DIR": str(tmp_path / "stamps"),
        "HEFESTO_BT_LOG_DEST": str(tmp_path / "log.txt"),
        "HEFESTO_RADIO_TRAVA": str(tmp_path / "radio.lock"),
        "HEFESTO_RADIO_DIARIO_ROOT": str(tmp_path / "diario.jsonl"),
        "HEFESTO_SYS_BLUETOOTH": str(vazio / "sys"),
        "HEFESTO_BT_LIB": str(vazio / "lib"),
        "HEFESTO_HID_DEVICES_DIR": str(vazio / "hid"),
        "HEFESTO_HID_DRIVERS_DIR": str(vazio / "hdrv"),
        "HEFESTO_USB_DEVICES_DIR": str(vazio / "usb"),
        "HEFESTO_USB_DRIVERS_DIR": str(vazio / "udrv"),
        "HEFESTO_REBIND_STAMP_DIR": str(vazio / "rebind"),
    }
    env.pop("SUDO_UID", None)
    env.pop("SUDO_USER", None)
    return env, mentira, adp_b


def _roda_a_vigia(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["bash", str(WATCHDOG), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return proc


def _chamadas(mentira: Path) -> list[str]:
    return (mentira / "chamadas").read_text(encoding="utf-8").splitlines()


def _log(env: dict[str, str]) -> str:
    arquivo = Path(env["HEFESTO_BT_LOG_DEST"])
    return arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""


class TestVigiaDoSdpOlhaOAdaptadorDoPareamento:
    """A vigia cura e promove o controle no adaptador do pareamento, achado pelo endereço.

    A-VIGIA-DO-SDP-OLHA-O-CONTROLE-NO-ADAPTADOR-DO-PAREAMENTO-01.
    """

    def test_o_controle_preso_no_segundo_adaptador_e_curado_nele(
        self, tmp_path: Path
    ) -> None:
        env, mentira, _ = _dois_adaptadores_de_mentira(
            tmp_path, conectado_em="hci1", grava_o_cache_de_b=True
        )
        _roda_a_vigia(env, "--sdp-cache-only")

        chamadas = [c for c in _chamadas(mentira) if c.startswith("call ")]
        assert chamadas == [f"call {OBJ_B}"], (
            "o Connect tem de ir ao objeto do adaptador cujo pareamento está sem "
            f"registro SDP, e a nenhum outro: {chamadas}"
        )
        assert "resolvido na tentativa 1" in _log(env)

    def test_o_indice_invertido_entre_boots_segue_o_endereco_do_adaptador(
        self, tmp_path: Path
    ) -> None:
        env, mentira, _ = _dois_adaptadores_de_mentira(
            tmp_path, conectado_em="hci0", grava_o_cache_de_b=True, invertido=True
        )
        _roda_a_vigia(env, "--sdp-cache-only")

        chamadas = [c for c in _chamadas(mentira) if c.startswith("call ")]
        assert chamadas == [f"call {OBJ_A}"], (
            "o segundo adaptador em disco é o hci0 deste boot: o Connect vai ao hci0 dele, "
            f"lido pelo endereço e não pela ordem das pastas: {chamadas}"
        )
        assert "resolvido na tentativa 1" in _log(env)

    def test_controle_ligado_no_primeiro_nao_acusa_o_segundo_de_travado(
        self, tmp_path: Path
    ) -> None:
        env, mentira, _ = _dois_adaptadores_de_mentira(tmp_path, conectado_em="hci0")
        proc = _roda_a_vigia(env, "--sdp-cache-only")

        assert not [c for c in _chamadas(mentira) if c.startswith("call ")], (
            "o pareamento de hci1 não tem objeto conectado: não há o que curar nele, "
            "e o objeto de hci0 é de outro adaptador"
        )
        saida = proc.stdout + _log(env)
        assert FRASE_DO_RESET not in saida, (
            "a vigia acusou controle travado sobre um controle são, ligado em outro adaptador"
        )
        assert "ZUMBI" not in saida

    def test_adaptador_sem_endereco_lido_nao_cai_no_objeto_de_outro(
        self, tmp_path: Path
    ) -> None:
        env, mentira, _ = _dois_adaptadores_de_mentira(
            tmp_path, conectado_em="hci1", endereco_de_b=False
        )
        proc = _roda_a_vigia(env, "--sdp-cache-only")

        assert not [c for c in _chamadas(mentira) if c.startswith("call ")]
        assert FRASE_DO_RESET not in proc.stdout + _log(env)
        assert "sem objeto D-Bus" in proc.stdout, (
            "sem o hciN do adaptador, o pareamento é o caso de adaptador ausente"
        )

    def test_a_promocao_do_bond_temporario_escolhe_o_adaptador_do_controle(
        self, tmp_path: Path
    ) -> None:
        env, mentira, _ = _dois_adaptadores_de_mentira(
            tmp_path, conectado_em="hci1", cache_b=CACHE_SAO, bonded_em_b=False
        )
        _roda_a_vigia(env)

        chamadas = [c for c in _chamadas(mentira) if c.startswith("btctl ")]
        alvo = f"btctl select {ADAPTER_B}"
        assert alvo in chamadas, f"o pair ficou sem o select do adaptador do controle: {chamadas}"
        for verbo in ("pair", "trust"):
            quando = f"btctl {verbo} {CONTROLE}"
            assert quando in chamadas, chamadas
            assert chamadas[chamadas.index(quando) - 1] == alvo, (
                f"o {verbo} tem de vir logo depois do select do adaptador: {chamadas}"
            )
        assert f"btctl select {ADAPTER}" not in chamadas

    def test_sem_o_endereco_do_adaptador_a_promocao_espera_o_proximo_tique(
        self, tmp_path: Path
    ) -> None:
        env, mentira, _ = _dois_adaptadores_de_mentira(
            tmp_path,
            conectado_em="hci1",
            cache_b=CACHE_SAO,
            bonded_em_b=False,
            endereco_de_b=False,
        )
        _roda_a_vigia(env)

        assert not [c for c in _chamadas(mentira) if c.startswith("btctl ")], (
            "pair sem select cairia no adaptador padrão, que não conhece o aparelho"
        )
        assert not list(Path(env["HEFESTO_BT_STAMP_DIR"]).glob("promoted-*")), (
            "a marca de «já tentei neste boot» não pode ser gravada sem a tentativa"
        )
