from __future__ import annotations

import contextlib
import functools
import hashlib
import io
import json
import os
import shutil
import socket
import tarfile
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.interface import atualizacoes as tela
from tests.unit.apoio_o_fixar_proton_desinstala_as_que_sobram import _vdf
from tests.unit.test_o_proton_novo_so_entra_se_passar import _proton_de_mentira

VELHA = "GE-Proton11-7-x86_64"
NOVA = "GE-Proton11-12-x86_64"
MAIS_VELHA = "GE-Proton11-5-x86_64"
URL_DO_TAR = f"https://exemplo.invalid/{NOVA}.tar.gz"
URL_DA_SOMA = f"https://exemplo.invalid/{NOVA}.sha512sum"


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    return casa


@pytest.fixture(autouse=True)
def trava_da_rede(monkeypatch: pytest.MonkeyPatch) -> Any:
    pedidos: list[object] = []

    def _conectar(sock: socket.socket, endereco: object) -> None:
        pedidos.append(endereco)
        raise OSError(f"o teste foi à rede: {endereco}")

    def _resolver(host: object, *_a: object, **_k: object) -> list[object]:
        pedidos.append(host)
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket.socket, "connect", _conectar)
    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    yield pedidos
    assert not pedidos, f"o teste foi à rede: {pedidos}"


def _tarball(tmp: Path, nome: str) -> bytes:
    origem = _proton_de_mentira(tmp / "origem" / nome)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(origem, arcname=nome)
    return buf.getvalue()


class _Rede:
    def __init__(self, mapa: dict[str, bytes]) -> None:
        self.mapa = mapa

    def ler(self, url: str) -> bytes:
        if url not in self.mapa:
            raise OSError("sem rede")
        return self.mapa[url]

    def baixar(self, url: str, destino: Path, passo: at.Passo, _sha: str = "") -> None:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(self.ler(url))
        passo.fracao(1.0)


@pytest.fixture
def steam(lar: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    raiz = lar / ".steam" / "steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "steamapps").mkdir()
    _proton_de_mentira(raiz / "compatibilitytools.d" / VELHA)
    (raiz / "compatibilitytools.d" / VELHA / pp.MANIFEST_BASENAME).write_text(
        "{}", encoding="utf-8")
    (raiz / "config" / "config.vdf").write_text(_vdf({"10": VELHA, "20": VELHA}),
                                                encoding="utf-8")
    cache = pp.default_cache_dir()
    cache.mkdir(parents=True)
    (cache / f"{VELHA}.tar.gz").write_bytes(_tarball(tmp_path / "v", VELHA))
    (cache / f"{MAIS_VELHA}.tar.gz").write_bytes(b"sobra de uma subida antiga")
    nova = _tarball(tmp_path / "n", NOVA)
    release = {"tag_name": "GE-Proton11-12", "assets": [
        {"name": f"{NOVA}.tar.gz", "browser_download_url": URL_DO_TAR},
        {"name": f"{NOVA}.sha512sum", "browser_download_url": URL_DA_SOMA}]}
    rede = _Rede({pp.GE_ULTIMA_API: json.dumps(release).encode(), URL_DO_TAR: nova,
                  URL_DA_SOMA: f"{hashlib.sha512(nova).hexdigest()}  x\n".encode()})
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    monkeypatch.setattr(pp, "_ler_da_rede", rede.ler)
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge",
                        functools.partial(pp.baixar_a_ultima_do_ge, ler=rede.ler))
    monkeypatch.setattr(pa, "_baixar", rede.baixar)
    monkeypatch.setattr(censo, "proton_em_uso",
                        lambda *a, **k: censo.ProtonEmUso(frozenset(), ()))
    monkeypatch.setattr(censo, "casas_do_heroic", lambda *a, **k: ((), ()))
    monkeypatch.setattr(troca, "_jogo_aberto", lambda: False)
    return {"raiz": raiz, "compat": raiz / "compatibilitytools.d", "cache": cache,
            "vdf": raiz / "config" / "config.vdf", "rede": rede}


def _so_o_proton() -> list[at.Peca]:
    return [p for p in pa.registro() if p.id == "proton"]


def _rodar(lista: list[at.Peca], ids: list[str], **k: Any) -> int:
    at.conferir(rede=True, lista=lista)
    return at.rodar(ids, lista=lista, jogo_aberto=lambda: False, reiniciar=lambda: True,
                    reabrir=lambda: True, dormir=k.pop("dormir", lambda _s: None), **k)


def _tarballs(cache: Path) -> list[str]:
    return sorted(p.name.removesuffix(".tar.gz") for p in cache.glob("*.tar.gz"))


def _a_velha_pela_rede(steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
    guardado = (steam["cache"] / f"{VELHA}.tar.gz").read_bytes()
    pedidos: list[str] = []

    def de_novo(url: str, destino: Path) -> None:
        pedidos.append(url)
        destino.write_bytes(guardado)

    monkeypatch.setattr(pp, "baixar_a_release", de_novo)
    return pedidos


def test_o_proton_sobe_troca_os_jogos_apaga_a_velha_na_mesma_passada_e_ela_volta_pela_rede(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos = _a_velha_pela_rede(steam, monkeypatch)
    lista = _so_o_proton()
    assert _rodar(lista, ["proton"]) == 0, at.ler_o_andamento()
    linha = at.ler_o_andamento()["pecas"][0]
    assert linha["selo"] == at.PRONTA and linha["etapas"] == dict.fromkeys(at.ETAPAS, "feito")
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {NOVA}, "a referência de todo jogo vai para a nova"
    assert sorted(p.name for p in steam["compat"].iterdir()) == [NOVA], "a velha sai da Steam"
    assert _tarballs(steam["cache"]) == [NOVA], "no cache fica só a nova; a anterior sai junto"
    assert at.ler_as_anteriores()["proton"]["anterior"] == "11-7"
    assert at.voltar("proton", lista=lista) == ""
    assert pedidos == [pp._load_conf(None)["url"]]
    assert sorted(p.name for p in steam["compat"].iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}, "a volta troca a referência de volta"


def test_o_proton_que_nao_sobe_nao_apaga_nada(steam: dict[str, Any],
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    def _nao_extrai(*_a: object, **_k: object) -> None:
        raise OSError("o tar não abriu")

    monkeypatch.setattr(pp, "ensure_pinned_proton", _nao_extrai)
    lista = _so_o_proton()
    assert _rodar(lista, ["proton"]) == 1
    assert at.ler_o_andamento()["pecas"][0]["selo"] == at.FALHOU
    assert sorted(p.name for p in steam["compat"].iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}
    assert VELHA in _tarballs(steam["cache"]), "a velha só sai depois que a nova subiu"


def test_o_vigia_tambem_apaga_a_anterior_na_mesma_passada_e_o_voltar_a_baixa(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cache, compat = steam["cache"], steam["compat"]
    _a_velha_pela_rede(steam, monkeypatch)
    rede = steam["rede"]

    def baixar(url: str, destino: Path) -> None:
        destino.write_bytes(rede.ler(url))

    baixada = pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=baixar)
    assert baixada.estado == "baixada"
    conf = pp._load_conf(None)
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        == "instalada"
    pp.lock_proton_for_all_games(conf=conf, todos=True)
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA]
    assert pp._ler_registro(cache).get("anterior") == VELHA
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    lista = _so_o_proton()
    assert at.anteriores_a_mostrar(lista)["proton"]["anterior"] == "11-7"
    monkeypatch.setattr(pp, "_steam_gate", lambda: "steam_aberta")
    assert at.voltar("proton", lista=lista) == "a Steam está aberta"
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    assert sorted(p.name for p in compat.iterdir()) == [NOVA], "a Steam aberta não mexe em nada"
    assert at.voltar("proton", lista=lista) == ""
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}, "algum jogo ficou sem a pasta do Proton dele"
    assert "proton" not in at.anteriores_a_mostrar(lista), "a anterior volta uma vez só"


def _subir_a_nova(steam: dict[str, Any]) -> None:
    cache, compat, rede = steam["cache"], steam["compat"], steam["rede"]

    def baixar(url: str, destino: Path) -> None:
        destino.write_bytes(rede.ler(url))

    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=baixar).estado == "baixada"
    conf = pp._load_conf(None)
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        == "instalada"
    pp.lock_proton_for_all_games(conf=conf, todos=True)


def test_a_anterior_sai_do_cache_logo_e_ainda_volta_pela_rede(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cache, compat = steam["cache"], steam["compat"]
    pedidos = _a_velha_pela_rede(steam, monkeypatch)
    _subir_a_nova(steam)
    registro = pp._ler_registro(cache)
    assert registro.get("anterior_url") == pp._load_conf(None)["url"]
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA], "o pacote da anterior ficou no cache"
    lista = _so_o_proton()
    assert at.anteriores_a_mostrar(lista)["proton"]["anterior"] == "11-7"
    assert at.voltar("proton", lista=lista) == ""
    assert pedidos == [registro["anterior_url"]]
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]


def test_a_anterior_sem_rede_recusa_e_nao_mexe_em_nada(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    cache, compat = steam["cache"], steam["compat"]
    _subir_a_nova(steam)
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA]

    def sem_rede(url: str, destino: Path) -> None:
        raise OSError("sem rede")

    monkeypatch.setattr(pp, "baixar_a_release", sem_rede)
    lista = _so_o_proton()
    assert at.voltar("proton", lista=lista) == f"{VELHA} não voltou do cache"
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {NOVA}
    assert at.anteriores_a_mostrar(lista)["proton"]["anterior"] == "11-7"


def test_a_volta_sem_rede_nao_escreve_na_tela_e_o_fato_vai_ao_log(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from structlog.testing import capture_logs

    from hefesto_dualsense4unix.interface.pacotes import atualizacoes as pacote

    cache, compat = steam["cache"], steam["compat"]
    _subir_a_nova(steam)
    pp.apagar_as_sobras()

    def sem_rede(url: str, destino: Path) -> None:
        raise OSError("sem rede")

    monkeypatch.setattr(pp, "baixar_a_release", sem_rede)
    monkeypatch.setattr(at, "_jogo_aberto", lambda: False)
    monkeypatch.setattr(pacote, "_repintar", lambda: None)
    monkeypatch.setattr(at, "pecas", _so_o_proton)
    with capture_logs() as registro, pytest.raises(RuntimeError):
        pacote.voltar(None, {"v": "proton"}, None)
    assert at.anteriores_a_mostrar(_so_o_proton())["proton"]["anterior"] == "11-7"
    html = tela.html_das_anteriores(at.anteriores_a_mostrar(_so_o_proton()), ["proton"])
    assert pp.NAO_VOLTOU_DO_CACHE not in html and "Voltar a 11-7" in html

    pp._gravar_registro(cache, {**pp._ler_registro(cache), "marcadas_pelo_autor": [NOVA]})
    with capture_logs() as registro_da_fila, pytest.raises(at.EtapaFalhouError) as erro:
        pa._instalar_o_proton(at.Passo(), {})
    linha = tela._linha_do_andamento({"id": "proton", "nome": "GE-Proton", "selo": at.FALHOU,
                                      "motivo": str(erro.value), "de": "11-12"})
    assert pp.NAO_VOLTOU_DO_CACHE not in linha, linha
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    for eventos in (registro, registro_da_fila):
        assert [e.get("versao") for e in eventos
                if e["event"] == "proton_nao_voltou_do_cache"] == [VELHA], eventos


def test_o_endereco_de_cada_versao_baixada_fica_no_registro(steam: dict[str, Any]) -> None:
    cache = steam["cache"]
    _subir_a_nova(steam)
    registro = pp._ler_registro(cache)
    assert pp._url_da(NOVA, pp._load_conf(None), registro) == URL_DO_TAR
    for n in (13, 14, 15):
        pp._gravar_registro(cache, {"name": f"GE-Proton11-{n}-x86_64",
                                    "url": f"https://exemplo.invalid/{n}.tar.gz", "sha256": "0" * 64})
    guardados = pp._ler_registro(cache)["url_de"]
    assert list(guardados) == [f"GE-Proton11-{n}-x86_64" for n in (13, 14, 15)]


def test_a_anterior_sem_endereco_fica_no_cache(steam: dict[str, Any]) -> None:
    cache = steam["cache"]
    _subir_a_nova(steam)
    registro = pp._ler_registro(cache)
    pp._gravar_registro(cache, {**registro, "anterior_url": ""})
    pp.apagar_as_sobras()
    assert _tarballs(cache) == [NOVA, VELHA]


def test_o_download_seguinte_nao_apaga_a_soma_da_anterior(steam: dict[str, Any]) -> None:
    cache = steam["cache"]
    _subir_a_nova(steam)
    antes = pp._ler_registro(cache)
    pp._gravar_registro(cache, {"name": "GE-Proton11-13-x86_64",
                                "url": "https://exemplo.invalid/x.tar.gz", "sha256": "0" * 64})
    depois = pp._ler_registro(cache)
    for chave in ("anterior", "anterior_sha256", "anterior_em", "anterior_url"):
        assert depois.get(chave) == antes.get(chave), chave


def test_a_extracao_viva_nao_e_sobra_e_o_apagar_espera_a_trava(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    compat, cache = steam["compat"], steam["cache"]
    viva = compat / f".{NOVA}.hefesto-extract-{os.getpid()}"
    (viva / NOVA).mkdir(parents=True)
    pp.apagar_as_sobras()
    assert viva.is_dir(), "a pasta da extração em curso saiu como sobra"
    shutil.rmtree(viva)
    soma = pp.sha256_of_file
    durante: list[bool] = []

    def no_meio_da_extracao(caminho: Path) -> str:
        fio = threading.Thread(target=pp.apagar_as_sobras)
        fio.start()
        fio.join(0.5)
        durante.append(fio.is_alive())
        monkeypatch.setattr(pp, "sha256_of_file", soma)
        fios.append(fio)
        return soma(caminho)

    fios: list[threading.Thread] = []
    monkeypatch.setattr(pp, "sha256_of_file", no_meio_da_extracao)
    pp._extract_verified_tarball(cache / f"{VELHA}.tar.gz", VELHA, compat)
    fios[0].join(10)
    assert durante == [True], "o apagar das sobras correu no meio da extração"
    assert pp.pinned_proton_installed(VELHA, compat)


def test_a_versao_que_reprova_na_ficha_nao_se_extrai_de_novo(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    cache, compat = steam["cache"], steam["compat"]
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=lambda url, destino:
                                    destino.write_bytes(steam["rede"].ler(url))).estado == "baixada"
    monkeypatch.setattr(qp, "ficha", lambda pasta, *_a, **_k: qp.Ficha(
        versao=pasta.name, faltas=["sem a string do contrato"]))
    extraidas: list[str] = []
    extrair = pp._extract_verified_tarball
    monkeypatch.setattr(pp, "_extract_verified_tarball", lambda tar, nome, pasta: (
        extraidas.append(nome), extrair(tar, nome, pasta))[1])
    conf = pp._load_conf(None)
    for _ in range(3):
        feito = pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache)
        assert feito.estado == "reprovou" and "sem a string do contrato" in feito.detalhe
    assert extraidas == [NOVA]
    assert "sem a string do contrato" in pa.versoes_do_proton(True).revisar
    monkeypatch.setattr(qp, "contrato_da_ficha", lambda: "outro contrato")
    pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache)
    assert extraidas == [NOVA, NOVA], "o contrato novo não conferiu de novo"


def test_o_vigia_com_jogo_aberto_nao_baixa(steam: dict[str, Any],
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    baixadas: list[object] = []
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", lambda *a, **k: baixadas.append(a))
    monkeypatch.setattr(pp, "_jogo_aberto", lambda: True)
    args = argparse.Namespace(cache_dir=None, compat_dir=None, offline=False)
    pp._atualizar_o_proton(pp._load_conf(None), args, "manter", forcar=False)
    assert baixadas == []


def _tar_do_umu(caminho: Path) -> Path:
    with tarfile.open(caminho, "w") as tar:
        info = tarfile.TarInfo("umu/umu-run")
        info.size, info.mode = 10, 0o755
        tar.addfile(info, io.BytesIO(b"#!/bin/sh\n"))
    return caminho


def test_o_umu_troca_o_link_apaga_as_velhas_e_o_pacote_baixado(lar: Path) -> None:
    pasta_do_cache = pa._cache() / "umu"
    pasta_do_cache.mkdir(parents=True)
    dados: dict[str, Any] = {}
    for versao in ("1.4.2", "1.4.3", "1.4.4"):
        tar = _tar_do_umu(pasta_do_cache / f"umu-launcher-{versao}-zipapp.tar")
        dados = {"tar": str(tar), "tag": versao}
        dados.update(pa._instalar_o_umu(at.Passo(), dados))
        pa._aplicar_o_umu(at.Passo(), dados)
    casa = lar / ".local" / "bin" / "umu-run"
    assert "1.4.4" in str(casa.resolve()), "a referência vai para a nova"
    assert sorted(p.name for p in pa._pasta_do_umu().iterdir()) == ["1.4.3", "1.4.4", "atual"]
    assert sorted(p.name for p in pasta_do_cache.iterdir()) == [
        "umu-launcher-1.4.4-zipapp.tar"], "o pacote baixado das versões que saíram sai junto"


def _peca_do_python(feito: list[str]) -> at.Peca:
    def baixar(_p: at.Passo, _d: dict[str, Any]) -> dict[str, Any]:
        return {"pacotes": {"evdev": ["1.9.3", "2.0.0"]}}

    return at.Peca("python", "Python", "As bibliotecas", "O serviço",
                   lambda rede: at.Versoes("", "1" if rede else None, rotulo="1 pacote",
                                           nova=True),
                   baixar, None, None, lambda anterior: feito.append(str(anterior.get("dados"))))


def test_a_peca_sem_numero_de_versao_tambem_volta_pela_tela() -> None:
    feito: list[str] = []
    lista = [_peca_do_python(feito)]
    assert _rodar(lista, ["python"]) == 0
    html = tela.html_das_anteriores(at.ler_as_anteriores(), ["python"])
    assert 'data-gesto="voltar-a-anterior" data-v="python"' in html, html
    assert ">Voltar a <" not in html and ">Voltar a  <" not in html
    assert at.voltar("python", lista=lista, jogo_aberto=lambda: False) == ""
    assert feito and "evdev" in feito[0]


def test_o_comando_que_trava_calado_respeita_o_teto() -> None:
    inicio = time.monotonic()
    rc, ultima = pa._comando(["sleep", "8"], teto_s=0.5)
    assert time.monotonic() - inicio < 5, "o teto vale também para o comando que não escreve"
    assert rc == 124, (rc, ultima)


def test_o_teto_solta_a_fila_mesmo_com_o_grupo_fora_do_alcance(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import signal

    pids: list[int] = []

    def _recusado(_pgid: int, _sinal: int) -> None:
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "killpg", _recusado)
    inicio = time.monotonic()
    try:
        rc, ultima = pa._comando(["sh", "-c", "echo $$; exec sleep 30"], teto_s=0.5,
                                 linha=lambda t: pids.extend([int(t)] if t.isdigit() else []))
    finally:
        for pid in pids:
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
    assert time.monotonic() - inicio < 20, "o teto vale também para o comando que não se mata"
    assert rc == 124, (rc, ultima)
    assert pids, "a linha do comando chegou antes do teto"


def _peca(ident: str, feito: list[str], *, espera: list[bool] | None = None,
          falha: str = "") -> at.Peca:
    def instalar(_p: at.Passo, _d: dict[str, Any]) -> None:
        if espera is not None and not espera[0]:
            raise at.EsperaError("há trabalho em voo", lambda: espera[0])
        if falha:
            raise at.EtapaFalhouError(falha)
        feito.append(ident)

    return at.Peca(ident, ident.upper(), "dica", "todos",
                   lambda rede: at.Versoes("1.0", "1.1" if rede else None),
                   None, instalar, None, lambda _a: None)


def test_o_clique_no_atualizar_termina_cada_peca_num_dos_tres_estados(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import atualizacoes as gestos

    feito: list[str] = []
    livre = [False]
    vistas: list[str] = []
    lista = [_peca("a", feito), _peca("b", feito, espera=livre),
             _peca("c", feito, falha="sem rede")]
    monkeypatch.setattr(at, "pecas", lambda: lista)
    at.conferir(rede=True, lista=lista)

    def dormir(_s: float) -> None:
        vistas.append(tela.html_do_andamento(at.ler_o_andamento(), rodando=True))
        livre[0] = True

    def soltar(ids: list[str]) -> bool:
        at.rodar(ids, lista=lista, jogo_aberto=lambda: False, reiniciar=lambda: True,
                 reabrir=lambda: True, dormir=dormir)
        return True

    monkeypatch.setattr(at, "soltar", soltar)
    gestos.TELA.update({"vista": "pergunta", "reinstalar": set()})
    gestos.atualizar(None, {}, None)  # type: ignore[arg-type]
    assert vistas and "Esperando: há trabalho em voo" in vistas[0], "a espera aparece na tela"
    fim = tela.html_do_andamento(at.ler_o_andamento(), rodando=False)
    assert feito == ["a", "b"], "a que esperava subiu sozinha quando a condição sumiu"
    assert fim.count('class="mp-l ok"') == 3, "a, b e o serviço: «Atualizado»"
    assert "Falhou: sem rede" in fim
    assert 'data-gesto="atualizacoes-tentar"' in fim


def _marcar_a_nova(steam: dict[str, Any], *, lista: list[dict[str, Any]]) -> None:
    release = json.loads(steam["rede"].mapa[pp.GE_ULTIMA_API])
    marcada = {**release, "name": "GE-Proton11-12 Released - bugged, do not use."}
    steam["rede"].mapa[pp.GE_ULTIMA_API] = json.dumps(marcada).encode()
    steam["rede"].mapa[pp.GE_RELEASES_API] = json.dumps([marcada, *lista]).encode()


def test_a_versao_que_o_autor_marca_nao_sobe_e_a_instalada_volta_a_anterior(
        steam: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    import argparse

    cache, compat = steam["cache"], steam["compat"]
    _marcar_a_nova(steam, lista=[])
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True).estado == "marcada"
    assert _tarballs(cache) == [MAIS_VELHA, VELHA], "a marcada não se baixa"
    assert NOVA in pp.marcadas_no_registro(pp._ler_registro(cache))

    pp._gravar_registro(cache, {**pp._ler_registro(cache), "marcadas_pelo_autor": []})
    steam["rede"].mapa[pp.GE_ULTIMA_API] = json.dumps(
        {**json.loads(steam["rede"].mapa[pp.GE_ULTIMA_API]), "name": "GE-Proton11-12"}).encode()
    _subir_a_nova(steam)
    assert sorted(p.name for p in compat.iterdir()) == [NOVA, VELHA]
    _marcar_a_nova(steam, lista=[])
    args = argparse.Namespace(cache_dir=cache, compat_dir=compat, offline=False)
    pp._atualizar_o_proton(pp._load_conf(None), args, "manter", forcar=True)
    dito = capsys.readouterr().out
    assert f"atualizar: voltou {VELHA}" in dito, dito
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {VELHA}, "algum jogo ficou na versão marcada"
    assert pp.instalar_a_ultima_do_cache(pp._load_conf(None), compat_dir=compat,
                                         cache_dir=cache).estado in ("segurada", "marcada")


def test_a_escolha_feita_na_steam_depois_do_pino_fica_e_volta_com_o_pino_mais_novo(
        steam: dict[str, Any]) -> None:
    vdf = steam["vdf"]
    _subir_a_nova(steam)
    texto = vdf.read_text(encoding="utf-8")
    assert pp.extract_compat_tool_mapping(texto)["10"] == NOVA
    vdf.write_text(texto.replace(f'"{NOVA}"', '"proton_hotfix"', 1), encoding="utf-8")
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))["10"] \
        == "proton_hotfix"

    pp.lock_proton_for_all_games(conf=pp._load_conf(None), todos=True)
    mapa = pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert mapa["10"] == "proton_hotfix", "o vigia atropelou a escolha feita na Steam"
    assert mapa["20"] == NOVA
    assert pp.ler_jogos_fora_do_pino() == ["10"]
    assert pp.devolver_os_que_o_pino_alcancou(NOVA) == [], "o mesmo pino não devolve"

    assert pp.devolver_os_que_o_pino_alcancou("GE-Proton11-13-x86_64") == ["10"]
    assert pp.ler_jogos_fora_do_pino() == []
    pp.lock_proton_for_all_games(conf=pp._load_conf(None), todos=True)
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))["10"] == NOVA


MEIO = "GE-Proton11-10-x86_64"


def _preso_na_marcada_sem_anterior(steam: dict[str, Any], tmp_path: Path, *,
                                   pre: bool = False) -> None:
    cache, compat, rede = steam["cache"], steam["compat"], steam["rede"]
    _subir_a_nova(steam)
    pp.apagar_as_sobras()
    registro = pp._ler_registro(cache)
    pp._gravar_registro(cache, {**{k: v for k, v in registro.items()
                                   if not k.startswith("anterior")},
                                "anterior": "", "anterior_sha256": "", "anterior_url": ""})
    shutil.rmtree(compat / VELHA, ignore_errors=True)
    (cache / f"{VELHA}.tar.gz").unlink(missing_ok=True)
    meio = _tarball(tmp_path / "m", MEIO)
    url_do_meio = f"https://exemplo.invalid/{MEIO}.tar.gz"
    rede.mapa[url_do_meio] = meio
    rede.mapa[f"https://exemplo.invalid/{MEIO}.sha512sum"] = \
        f"{hashlib.sha512(meio).hexdigest()}  x\n".encode()
    release_do_meio = {"tag_name": "GE-Proton11-10", "name": "GE-Proton11-10 Released",
                       "assets": [
                           {"name": f"{MEIO}.tar.gz", "browser_download_url": url_do_meio},
                           {"name": f"{MEIO}.sha512sum",
                            "browser_download_url": f"https://exemplo.invalid/{MEIO}.sha512sum"}]}
    if pre:
        release = json.loads(rede.mapa[pp.GE_ULTIMA_API])
        rede.mapa[pp.GE_ULTIMA_API] = json.dumps({**release, "prerelease": True}).encode()
        rede.mapa[pp.GE_RELEASES_API] = json.dumps(
            [{**release, "prerelease": True}, release_do_meio]).encode()
    else:
        _marcar_a_nova(steam, lista=[release_do_meio])
    pp._gravar_registro(cache, {**pp._ler_registro(cache), "consultada_em": 0})
    assert pp._ler_registro(cache).get("anterior") == ""
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]


def test_preso_na_marcada_sem_anterior_o_atualizar_vai_para_a_mais_nova_sem_marca(
        steam: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
        pp.baixar_a_ultima_do_ge, baixar=lambda url, destino: destino.write_bytes(
            steam["rede"].ler(url))))
    args = argparse.Namespace(conf=None, cache_dir=cache, compat_dir=compat, offline=False)
    assert pp._cmd_atualizar(args) == 0
    dito = capsys.readouterr().out
    assert f"atualizar: voltou {MEIO}" in dito, dito
    assert sorted(p.name for p in compat.iterdir()) == [MEIO], "a marcada ficou na Steam"
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {MEIO}, "algum jogo ficou na versão marcada"
    assert _tarballs(cache) == [MEIO], "o pacote da marcada ficou no cache"


def test_preso_na_marcada_sem_anterior_o_botao_da_tela_sai_dela(
        steam: dict[str, Any], tmp_path: Path) -> None:
    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    versoes = pa.versoes_do_proton(True)
    assert (versoes.instalada, versoes.publicada) == ("11-12", "11-10")
    assert versoes.tem_nova(), "a tela não oferece sair da marcada"
    assert _rodar(_so_o_proton(), ["proton"]) == 0, at.ler_o_andamento()
    assert sorted(p.name for p in compat.iterdir()) == [MEIO]
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {MEIO}
    assert _tarballs(cache) == [MEIO]


def test_o_pre_lancamento_nao_sobe(steam: dict[str, Any], tmp_path: Path) -> None:
    cache = steam["cache"]
    _preso_na_marcada_sem_anterior(steam, tmp_path, pre=True)
    feito = pp.baixar_a_ultima_do_ge(
        cache, forcar=True, baixar=lambda url, destino: destino.write_bytes(
            steam["rede"].ler(url)))
    assert (feito.estado, feito.versao) == ("baixada", MEIO), feito
    assert NOVA in pp.marcadas_no_registro(pp._ler_registro(cache))


def test_sem_como_rodar_a_ficha_a_nova_nao_sobe_nem_fica_na_steam(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    cache, compat = steam["cache"], steam["compat"]
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=lambda url, destino:
                                    destino.write_bytes(steam["rede"].ler(url))).estado == "baixada"

    def sem_ficha(*_a: object, **_k: object) -> qp.Ficha:
        raise OSError("a ficha não roda")

    monkeypatch.setattr(qp, "ficha", sem_ficha)
    feito = pp.instalar_a_ultima_do_cache(pp._load_conf(None), compat_dir=compat, cache_dir=cache)
    assert feito.estado != "instalada", feito
    assert sorted(p.name for p in compat.iterdir()) == [VELHA], "a nova sem ficha ficou na Steam"


def test_a_velha_que_um_jogo_fora_do_pino_usa_fica_e_o_pacote_dela_sai(
        steam: dict[str, Any]) -> None:
    vdf, compat, cache = steam["vdf"], steam["compat"], steam["cache"]
    _subir_a_nova(steam)
    texto = vdf.read_text(encoding="utf-8")
    vdf.write_text(texto.replace(f'"{NOVA}"', f'"{VELHA}"', 1), encoding="utf-8")
    pp.lock_proton_for_all_games(conf=pp._load_conf(None), todos=True)
    assert pp.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))["10"] == VELHA
    pp.apagar_as_sobras()
    assert sorted(p.name for p in compat.iterdir()) == [NOVA, VELHA], \
        "a pasta que um jogo fora do pino usa saiu"
    assert _tarballs(cache) == [NOVA]


def test_a_velha_em_uso_agora_fica(steam: dict[str, Any]) -> None:
    import subprocess
    import sys

    compat, cache = steam["compat"], steam["cache"]
    _subir_a_nova(steam)
    vivo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)",
                             str(compat / VELHA / "proton")])
    try:
        pp.apagar_as_sobras()
        assert sorted(p.name for p in compat.iterdir()) == [NOVA, VELHA], \
            "a pasta em uso saiu"
    finally:
        vivo.kill()
        vivo.wait()
    pp.apagar_as_sobras()
    assert sorted(p.name for p in compat.iterdir()) == [NOVA]
    assert _tarballs(cache) == [NOVA]


def test_a_nova_reprovada_na_ficha_sai_do_cache_e_nao_se_baixa_de_novo(
        steam: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    cache, compat = steam["cache"], steam["compat"]
    baixados: list[str] = []

    def baixar(url: str, destino: Path) -> None:
        baixados.append(url)
        destino.write_bytes(steam["rede"].ler(url))

    monkeypatch.setattr(qp, "ficha", lambda pasta, *_a, **_k: qp.Ficha(
        versao=pasta.name, faltas=["sem a string do contrato"] if pasta.name == NOVA else []))
    assert pp.baixar_a_ultima_do_ge(cache, forcar=True, baixar=baixar).estado == "baixada"
    conf = pp._load_conf(None)
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        == "reprovou"
    pp.apagar_as_sobras()
    assert NOVA not in _tarballs(cache), "o pacote da reprovada ficou no cache"
    for forcar in (True, False):
        feito = pp.baixar_a_ultima_do_ge(cache, forcar=forcar, baixar=baixar)
        assert feito.estado == "reprovou" and "sem a string" in feito.detalhe, feito
    assert baixados == [URL_DO_TAR], "a reprovada se baixou de novo"
    assert pp.instalar_a_ultima_do_cache(conf, compat_dir=compat, cache_dir=cache).estado \
        != "instalada"
    assert sorted(p.name for p in compat.iterdir()) == [VELHA]


def test_a_sem_marca_reprovada_na_ficha_nao_se_extrai_a_cada_passada_e_a_marcada_segue(
        steam: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    from hefesto_dualsense4unix.integrations import qualificar_proton as qp

    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    monkeypatch.setattr(qp, "ficha", lambda pasta, *_a, **_k: qp.Ficha(
        versao=pasta.name, faltas=["sem a string do contrato"] if pasta.name == MEIO else []))
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
        pp.baixar_a_ultima_do_ge, baixar=lambda url, destino: destino.write_bytes(
            steam["rede"].ler(url))))
    extraidas: list[str] = []
    extrair = pp._extract_verified_tarball
    monkeypatch.setattr(pp, "_extract_verified_tarball", lambda tar, nome, pasta: (
        extraidas.append(nome), extrair(tar, nome, pasta))[1])
    args = argparse.Namespace(conf=None, cache_dir=cache, compat_dir=compat, offline=False)
    for _ in range(3):
        assert pp._cmd_atualizar(args) == 0
    dito = capsys.readouterr().out
    assert "sem a string do contrato" in dito, dito
    assert extraidas == [MEIO], "a reprovada se extraiu de novo a cada passada"
    assert sorted(p.name for p in compat.iterdir()) == [NOVA], "o PC ficou sem Proton"
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {NOVA}
    assert MEIO not in _tarballs(cache), "o pacote da reprovada ficou no cache"


@pytest.mark.parametrize("caminho", ["linha de comando", "botão da tela"])
def test_preso_na_marcada_sem_anterior_e_de_cache_vazio_baixa_a_sem_marca_e_troca(
        steam: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        caminho: str) -> None:
    import argparse

    cache, compat = steam["cache"], steam["compat"]
    _preso_na_marcada_sem_anterior(steam, tmp_path)
    for pacote in cache.glob("*.tar.gz"):
        pacote.unlink()
    registro = pp._ler_registro(cache)
    assert registro["name"] == NOVA and not registro.get("anterior")
    assert _tarballs(cache) == [] and sorted(p.name for p in compat.iterdir()) == [NOVA]
    if caminho == "linha de comando":
        monkeypatch.setattr(pp, "baixar_a_ultima_do_ge", functools.partial(
            pp.baixar_a_ultima_do_ge, baixar=lambda url, destino: destino.write_bytes(
                steam["rede"].ler(url))))
        args = argparse.Namespace(conf=None, cache_dir=cache, compat_dir=compat, offline=False)
        assert pp._cmd_atualizar(args) == 0
    else:
        assert pa.versoes_do_proton(True).tem_nova(), "a tela não oferece sair da marcada"
        assert _rodar(_so_o_proton(), ["proton"]) == 0, at.ler_o_andamento()
    assert sorted(p.name for p in compat.iterdir()) == [MEIO], "ficou preso na marcada"
    mapa = pp.extract_compat_tool_mapping(steam["vdf"].read_text(encoding="utf-8"))
    assert set(mapa.values()) == {MEIO}
    assert _tarballs(cache) == [MEIO]
