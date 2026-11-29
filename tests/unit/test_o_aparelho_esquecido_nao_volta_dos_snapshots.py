"""O APARELHO ESQUECIDO NÃO VOLTA DOS SNAPSHOTS.

Decisão: D-2911-O-APARELHO-ESQUECIDO-NAO-VOLTA-DOS-SNAPSHOTS.

Pasta de mentira, sem BlueZ: o esquecer tira o aparelho de toda cópia, a poda
filtra pelas lápides e dá prazo ao «melhor», o autorestore devolve só o que
estava no disco até a queda e o restore manual pula o par enterrado.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AUTORESTORE = RAIZ / "scripts" / "bt_bonds_autorestore.sh"
SNAPSHOT = RAIZ / "scripts" / "bt_bonds_snapshot.sh"
RESTORE = RAIZ / "scripts" / "bt_bonds_restore.sh"
PONTE = RAIZ / "scripts" / "bt_ponte_privilegiada.sh"

ADAPTADOR = "AA:BB:CC:00:00:01"
FONE = "AA:BB:CC:00:00:02"
CONTROLE = "AA:BB:CC:00:00:03"

BOOT = "boot-do-ensaio-2911"
AGORA = int(time.time())
PRAZO_S = 3600


def _nome(epoch: int, sufixo: str = "1") -> str:
    return time.strftime("%Y%m%d-%H%M%S", time.localtime(epoch)) + f"-{sufixo}"


def _info(chave: str) -> str:
    return f"[General]\nName=Aparelho\n\n[LinkKey]\nKey={chave}\nType=4\nPINLength=0\n"


def _poe(raiz: Path, mac: str, chave: str = "K1", cache: bool = True) -> None:
    dev = raiz / ADAPTADOR / mac
    dev.mkdir(parents=True, exist_ok=True)
    (dev / "info").write_text(_info(chave), encoding="utf-8")
    if cache:
        c = raiz / ADAPTADOR / "cache"
        c.mkdir(exist_ok=True)
        (c / mac).write_text(
            "[General]\nName=Aparelho\n\n[ServiceRecords]\n0x1=2\n", encoding="utf-8"
        )


def _snapshot(acervo: Path, nome: str, macs: tuple[str, ...]) -> Path:
    snap = acervo / nome
    for mac in macs:
        _poe(snap, mac)
    (snap / ADAPTADOR / "settings").write_text("[General]\nDiscoverable=false\n", encoding="utf-8")
    return snap


def _bonds(destino: Path) -> set[str]:
    return {
        p.parent.name
        for p in destino.glob(f"{ADAPTADOR}/*/info")
        if "[LinkKey]" in p.read_text(encoding="utf-8")
    }


def _autorestore(acervo: Path, destino: Path) -> subprocess.CompletedProcess[str]:
    destino.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "SERVICE_RESULT"}
    env.update(
        HEFESTO_BT_BONDS_SRC=str(acervo),
        HEFESTO_BT_DST=str(destino),
        HEFESTO_BT_BOOT_ID=BOOT,
        HEFESTO_BT_AGORA=str(AGORA),
        HEFESTO_BT_LOG_DEST="none",
        SERVICE_RESULT="core-dump",
    )
    return subprocess.run(
        ["bash", str(AUTORESTORE), "--quiet"],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        check=False,
    )


def _snapshot_de_agora(fonte: Path, acervo: Path, **extra: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "SERVICE_RESULT"}
    env.update(
        HEFESTO_BT_SRC=str(fonte),
        HEFESTO_BT_SNAP_ROOT=str(acervo),
        HEFESTO_BT_LOG_DEST="none",
        HEFESTO_BT_AGORA=str(AGORA),
    )
    env.update(extra)
    return subprocess.run(
        ["bash", str(SNAPSHOT)],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        check=False,
    )


def _esquecer(lib: Path, acervo: Path, lapides: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in ("SUDO_UID", "SUDO_USER")}
    env.update(
        HEFESTO_BT_LIB=str(lib),
        HEFESTO_BT_BONDS_SRC=str(acervo),
        HEFESTO_BT_LAPIDES=str(lapides),
        HEFESTO_BT_LOG_DEST="none",
    )
    return subprocess.run(
        ["bash", str(PONTE), "esquecer"],
        input=f"{ADAPTADOR}\n{FONE}\n",
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        check=False,
    )


def _restore(acervo: Path, destino: Path, alvo: str) -> subprocess.CompletedProcess[str]:
    destino.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(HEFESTO_BT_BONDS_SRC=str(acervo), HEFESTO_BT_DST=str(destino))
    return subprocess.run(
        ["bash", str(RESTORE), alvo],
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        check=False,
    )


class TestOAutorestoreDevolveSoOQueEstavaNoDisco:
    def test_o_fone_que_ja_faltava_no_snapshot_sadio_nao_volta(self, tmp_path: Path) -> None:
        """D-2911-O-APARELHO-ESQUECIDO-NAO-VOLTA-DOS-SNAPSHOTS."""
        acervo, destino = tmp_path / "acervo", tmp_path / "bt"
        _snapshot(acervo, _nome(AGORA - 600, "a"), (FONE, CONTROLE))
        _snapshot(acervo, _nome(AGORA - 300, "b"), (CONTROLE,))
        _snapshot(acervo, _nome(AGORA - 2, "c") + "-queda", (CONTROLE,))

        proc = _autorestore(acervo, destino)

        assert proc.returncode == 0, proc.stderr
        assert _bonds(destino) == {CONTROLE}, "o aparelho que o snapshot sadio já não tinha voltou"

    def test_o_controle_que_a_queda_apagou_volta(self, tmp_path: Path) -> None:
        acervo, destino = tmp_path / "acervo", tmp_path / "bt"
        _snapshot(acervo, _nome(AGORA - 600, "a"), (FONE, CONTROLE))
        _snapshot(acervo, _nome(AGORA - 2, "b") + "-queda", (FONE,))
        _poe(destino, FONE)

        proc = _autorestore(acervo, destino)

        assert proc.returncode == 0, proc.stderr
        assert _bonds(destino) == {FONE, CONTROLE}

    def test_o_snapshot_da_queda_grava_o_sufixo(self, tmp_path: Path) -> None:
        fonte, acervo = tmp_path / "bt", tmp_path / "acervo"
        _poe(fonte, CONTROLE)

        proc = _snapshot_de_agora(fonte, acervo, SERVICE_RESULT="core-dump")

        assert proc.returncode == 0, proc.stderr
        assert [p.name.endswith("-queda") for p in acervo.iterdir() if p.is_dir()] == [True]


class TestOEsquecerTiraDeTodaCopia:
    def test_nenhum_snapshot_guarda_o_aparelho_e_o_restore_antigo_nao_o_devolve(
        self, tmp_path: Path
    ) -> None:
        lib, acervo, lapides = (
            tmp_path / "lib",
            tmp_path / "acervo",
            tmp_path / "acervo" / ".lapides",
        )
        _poe(lib, FONE)
        _poe(lib, CONTROLE)
        velho = _nome(AGORA - 7200, "a")
        recente = _nome(AGORA - 60, "b")
        _snapshot(acervo, velho, (FONE, CONTROLE))
        _snapshot(acervo, recente, (FONE.lower(), CONTROLE))

        proc = _esquecer(lib, acervo, lapides)

        assert proc.returncode == 0, proc.stderr
        for nome in (velho, recente):
            assert not list((acervo / nome).glob(f"*/{FONE}")), nome
            assert not list((acervo / nome).glob(f"*/{FONE.lower()}")), nome
            assert not list((acervo / nome).glob(f"*/cache/{FONE}")), nome
            assert (acervo / nome / ADAPTADOR / CONTROLE / "info").is_file()
        assert not (lib / ADAPTADOR / FONE).exists()

        destino = tmp_path / "volta"
        voltou = _restore(acervo, destino, velho)
        assert voltou.returncode == 0, voltou.stderr
        assert _bonds(destino) == {CONTROLE}

    def test_o_dry_run_nao_apaga_nada(self, tmp_path: Path) -> None:
        lib, acervo = tmp_path / "lib", tmp_path / "acervo"
        _poe(lib, FONE)
        snap = _snapshot(acervo, _nome(AGORA - 60), (FONE,))
        env = dict(os.environ)
        env.update(
            HEFESTO_BT_LIB=str(lib),
            HEFESTO_BT_BONDS_SRC=str(acervo),
            HEFESTO_BT_LAPIDES=str(acervo / ".lapides"),
            HEFESTO_BT_LOG_DEST="none",
            HEFESTO_PONTE_DRY_RUN="1",
        )
        proc = subprocess.run(
            ["bash", str(PONTE), "esquecer"],
            input=f"{ADAPTADOR}\n{FONE}\n",
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert (snap / ADAPTADOR / FONE / "info").is_file()
        assert "cópia de segurança" in proc.stdout


class TestORestoreManualPulaOEnterrado:
    def test_o_par_enterrado_depois_do_snapshot_fica_de_fora_e_o_texto_diz(
        self, tmp_path: Path
    ) -> None:
        acervo = tmp_path / "acervo"
        nome = _nome(AGORA - 7200)
        _snapshot(acervo, nome, (FONE, CONTROLE))
        (acervo / ".lapides").write_text(f"{AGORA - 60} {ADAPTADOR} {FONE}\n", encoding="utf-8")
        destino = tmp_path / "bt"

        proc = _restore(acervo, destino, nome)

        assert proc.returncode == 0, proc.stderr
        assert _bonds(destino) == {CONTROLE}
        assert FONE in proc.stdout and "pulado" in proc.stdout
        assert not (destino / ADAPTADOR / "cache" / FONE).exists()

    def test_o_par_repareado_depois_da_lapide_volta(self, tmp_path: Path) -> None:
        acervo = tmp_path / "acervo"
        nome = _nome(AGORA - 60)
        _snapshot(acervo, nome, (FONE,))
        (acervo / ".lapides").write_text(f"{AGORA - 7200} {ADAPTADOR} {FONE}\n", encoding="utf-8")
        destino = tmp_path / "bt"

        proc = _restore(acervo, destino, nome)

        assert proc.returncode == 0, proc.stderr
        assert _bonds(destino) == {FONE}


class TestAPodaFiltraPelasLapidesEDaPrazoAoMelhor:
    def test_o_melhor_inflado_por_aparelho_esquecido_nao_segura_a_poda(
        self, tmp_path: Path
    ) -> None:
        fonte, acervo = tmp_path / "bt", tmp_path / "acervo"
        _poe(fonte, CONTROLE)
        rico = _snapshot(acervo, _nome(AGORA - 5000, "r"), (FONE, CONTROLE, "AA:BB:CC:00:00:04"))
        pobres = [
            _snapshot(acervo, _nome(AGORA - 4000 + n, f"p{n}"), (CONTROLE,)) for n in range(3)
        ]
        (acervo / ".lapides").write_text(
            f"{AGORA - 10} {ADAPTADOR} {FONE}\n{AGORA - 10} {ADAPTADOR} AA:BB:CC:00:00:04\n",
            encoding="utf-8",
        )

        proc = _snapshot_de_agora(fonte, acervo, HEFESTO_BT_SNAP_KEEP="2")

        assert proc.returncode == 0, proc.stderr
        assert not rico.exists(), "a lápide não tirou o esquecido da conta do melhor"
        assert not list(acervo.glob(f"*/{ADAPTADOR}/{FONE}"))
        assert pobres[2].exists()

    def test_o_melhor_com_aparelho_vivo_passa_do_prazo_e_sai(self, tmp_path: Path) -> None:
        fonte, acervo = tmp_path / "bt", tmp_path / "acervo"
        _poe(fonte, CONTROLE)
        rico = _snapshot(acervo, _nome(AGORA - 40 * 86400, "r"), (FONE, CONTROLE))
        for n in range(3):
            _snapshot(acervo, _nome(AGORA - 4000 + n, f"p{n}"), (CONTROLE,))

        proc = _snapshot_de_agora(fonte, acervo, HEFESTO_BT_SNAP_KEEP="2")

        assert proc.returncode == 0, proc.stderr
        assert not rico.exists(), "o melhor ficou além do prazo"
        assert "passou de 30 dias" in proc.stdout

    def test_o_melhor_dentro_do_prazo_fica(self, tmp_path: Path) -> None:
        fonte, acervo = tmp_path / "bt", tmp_path / "acervo"
        _poe(fonte, CONTROLE)
        rico = _snapshot(acervo, _nome(AGORA - 5 * 86400, "r"), (FONE, CONTROLE))
        for n in range(3):
            _snapshot(acervo, _nome(AGORA - 4000 + n, f"p{n}"), (CONTROLE,))

        proc = _snapshot_de_agora(fonte, acervo, HEFESTO_BT_SNAP_KEEP="2")

        assert proc.returncode == 0, proc.stderr
        assert rico.exists()
        assert "preservado" in proc.stdout


class TestOutroAdaptadorEORestoreMaisRecente:
    def test_esquecer_num_adaptador_nao_tira_o_par_do_outro(self, tmp_path: Path) -> None:
        outro = "AA:BB:CC:00:00:11"
        lib, acervo = tmp_path / "lib", tmp_path / "acervo"
        _poe(lib, FONE)
        snap = _snapshot(acervo, _nome(AGORA - 60), (FONE,))
        (snap / outro / FONE).mkdir(parents=True)
        (snap / outro / FONE / "info").write_text(_info("K2"), encoding="utf-8")
        (snap / outro / "cache").mkdir()
        (snap / outro / "cache" / FONE).write_text("[ServiceRecords]\n0x1=2\n", encoding="utf-8")

        proc = _esquecer(lib, acervo, acervo / ".lapides")

        assert proc.returncode == 0, proc.stderr
        assert not (snap / ADAPTADOR / FONE).exists()
        assert (snap / outro / FONE / "info").is_file(), "apagou o par do outro adaptador"
        assert (snap / outro / "cache" / FONE).is_file()

    def test_o_latest_parte_do_snapshot_sadio_e_nao_do_da_queda(self, tmp_path: Path) -> None:
        acervo, destino = tmp_path / "acervo", tmp_path / "bt"
        _snapshot(acervo, _nome(AGORA - 600, "a"), (FONE, CONTROLE))
        _snapshot(acervo, _nome(AGORA - 2, "b") + "-queda", (CONTROLE,))

        proc = _restore(acervo, destino, "--latest")

        assert proc.returncode == 0, proc.stderr
        assert _bonds(destino) == {FONE, CONTROLE}, "o restore manual partiu do retrato do estrago"

    def test_so_com_o_snapshot_da_queda_o_latest_usa_ele(self, tmp_path: Path) -> None:
        acervo, destino = tmp_path / "acervo", tmp_path / "bt"
        _snapshot(acervo, _nome(AGORA - 2, "b") + "-queda", (CONTROLE,))

        proc = _restore(acervo, destino, "--latest")

        assert proc.returncode == 0, proc.stderr
        assert _bonds(destino) == {CONTROLE}
