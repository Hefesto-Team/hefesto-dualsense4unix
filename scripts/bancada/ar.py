from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Coroutine
from dataclasses import replace
from pathlib import Path
from typing import Any

from bancada import controle as ct
from bancada.contrato import RAIZ

RADIO = RAIZ / ".radio"
TRAVAS = Path(__file__).resolve().parent / "travas-ar.txt"
SDP = ct.GRAVACOES / "sdp-dualsense.json"
PROGRAMAS = ("btvirt", "bluetoothd", "btmon")
BLUETOOTHD = Path("/usr/local/bin/bancada-bluetoothd")
SOQUETE = "bt-server-bredrle"
ADAPTADORES = ("hci0", "hci1")
MODULOS_DO_KERNEL = ("hci_vhci", "uhid", "hid_playstation")
GUARDADOS = Path("/var/lib/bluetooth")
UNIDADE = "bluetooth.service"
CLASSE_DO_CONTROLE = 0x002508
ALCA, NOME, PRODUTO, DESCRITOR = 0x0000, 0x0100, 0x0202, 0x0206
SEMENTE = {"saida": 0xA2, "feature": 0x53}
SAIDA_NO_FIO = 0xA2
PRAZO_DO_AR_S = 20.0
PRAZO_DO_LACO_S = 15.0
CONTROLE, COMPUTADOR = "controle", "computador"


class SemRadioError(RuntimeError):
    pass


class RecusadoError(RuntimeError):
    pass


def fim_do_elemento(dados: bytes, onde: int) -> int:
    tamanho = dados[onde] & 0x07
    if tamanho < 5:
        return onde + 1 + (1 << tamanho if dados[onde] else 0)
    miolo = onde + 1 + (1 << (tamanho - 5))
    return miolo + int.from_bytes(dados[onde + 1:miolo], "big")


def partir(registro: bytes) -> dict[int, bytes]:
    onde, atributos = 1 + (1 << ((registro[0] & 0x07) - 5)), {}
    while onde < len(registro):
        meio = fim_do_elemento(registro, onde)
        fim = fim_do_elemento(registro, meio)
        atributos[int.from_bytes(registro[onde + 1:meio], "big")] = registro[meio:fim]
        onde = fim
    return atributos


def _com_tamanho(tipo: int, miolo: bytes) -> bytes:
    if len(miolo) < 0x100:
        return bytes([tipo | 5, len(miolo)]) + miolo
    return bytes([tipo | 6]) + len(miolo).to_bytes(2, "big") + miolo


def texto(miolo: bytes) -> bytes:
    return _com_tamanho(0x20, miolo)


def sequencia(*itens: bytes) -> bytes:
    return _com_tamanho(0x30, b"".join(itens))


def juntar(atributos: dict[int, bytes]) -> bytes:
    return sequencia(*(b"\x09" + n.to_bytes(2, "big") + v for n, v in sorted(atributos.items())))


def lista_do_descritor(descritor: bytes) -> bytes:
    return sequencia(sequencia(b"\x08\x22", texto(descritor)))


def ler_sdp(caminho: Path = SDP) -> tuple[str, list[dict[int, bytes]]]:
    cru = json.loads(caminho.read_text(encoding="utf-8"))
    return cru["origem"], [partir(bytes.fromhex(r)) for r in cru["registros"]]


def registros_do(corpo: ct.Corpo, caminho: Path = SDP) -> list[dict[int, bytes]]:
    novos = {NOME: texto(corpo.nome.encode()), DESCRITOR: lista_do_descritor(corpo.descritor),
             PRODUTO: b"\x09" + corpo.produto.to_bytes(2, "big")}
    registros = ler_sdp(caminho)[1]
    for registro in registros:
        registro.update({n: v for n, v in novos.items() if n in registro and (n != PRODUTO or DESCRITOR not in registro)})
    return registros


def com_a_variante(corpo: ct.Corpo, nome: str, caminho: Path = SDP) -> ct.Corpo:
    return replace(corpo, descritor=bytes.fromhex(json.loads(caminho.read_text(encoding="utf-8"))["variantes"][nome]))


def origem_das_pecas(corpo: ct.Corpo, *mais: str) -> str:
    origens = [corpo.origem, *(r.origem for r in corpo.respostas.values()), *mais]
    return "captura real" if all(o.startswith("captura real") for o in origens) else "suposta"


def origem_do_corpo(corpo: ct.Corpo, caminho: Path = SDP) -> str:
    return origem_das_pecas(corpo, ler_sdp(caminho)[0])


def do_guardado(texto_do_cache: str) -> list[dict[int, bytes]]:
    dentro = re.search(r"^\[ServiceRecords\]\n((?:0x.*\n?)+)", texto_do_cache, re.M)
    linhas = dentro.group(1).split() if dentro else []
    return [partir(bytes.fromhex(x.split("=", 1)[1])) for x in linhas]


def diferencas(lidos: list[dict[int, bytes]], nossos: list[dict[int, bytes]]) -> list[str]:
    fora = [] if len(lidos) == len(nossos) else [f"{len(lidos)} registros no lugar de {len(nossos)}"]
    for nosso, lido in zip(nossos, lidos, strict=False):
        fora += [f"0x{n:04x}" for n in sorted({*nosso, *lido}) if nosso.get(n) != lido.get(n)]
    return fora


def conferir_o_crc(tipo: str, dados: bytes) -> str:
    if len(dados) < 5:
        return "curto"
    return "certo" if ct.assinar(bytearray(dados), SEMENTE[tipo]) == dados else "errado"


def o_que_falta(radio: Path = RADIO, travas: Path = TRAVAS) -> str:
    if not (radio / "python" / "bumble").is_dir():
        return "falta o .radio/python/bumble"
    travado = travas.read_text(encoding="utf-8")
    for nome, versao in re.findall(r"^([\w-]+)==(\S+)", travado, re.M):
        if not (radio / "python" / f"{nome.replace('-', '_')}-{versao}.dist-info").is_dir():
            return f"o .radio/python não tem o {nome} {versao} do travas-ar.txt"
    escrito = dict(re.findall(r"^# (\w+) \S+ sha256:([0-9a-f]{64})$", travado, re.M))
    for nome in PROGRAMAS:
        programa = radio / "bin" / nome
        if not programa.is_file():
            return f"falta o .radio/bin/{nome}"
        if hashlib.sha256(programa.read_bytes()).hexdigest() != escrito.get(nome):
            return f"o .radio/bin/{nome} não é o do travas-ar.txt"
    return ""


def esperar(pronto: Callable[[], Any], prazo_s: float, o_que: str) -> Any:
    fim = time.monotonic() + prazo_s
    while not (veio := pronto()):
        if time.monotonic() > fim:
            raise TimeoutError(f"{o_que} não veio em {prazo_s:g} s")
        time.sleep(0.05)
    return veio


def _rodar(*comando: str) -> None:
    feito = subprocess.run(comando, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    if feito.returncode:
        raise RuntimeError(f"{' '.join(comando[:4])} saiu com {feito.returncode}: {feito.stderr.strip()[-300:]}")


def _bluez() -> Any:
    from hefesto_dualsense4unix.integrations import bluez_dbus

    return bluez_dbus.dono()


class Laco:
    def __init__(self) -> None:
        self.voltas = asyncio.new_event_loop()
        self._fio = threading.Thread(target=self.voltas.run_forever, name="bancada-ar", daemon=True)
        self._fio.start()

    def fazer(self, tarefa: Coroutine[Any, Any, Any], prazo_s: float = PRAZO_DO_LACO_S) -> Any:
        futuro = asyncio.run_coroutine_threadsafe(tarefa, self.voltas)
        try:
            return futuro.result(prazo_s)
        except TimeoutError:
            futuro.cancel()
            raise

    def fechar(self) -> None:
        self.voltas.call_soon_threadsafe(self.voltas.stop)
        self._fio.join(timeout=5.0)


def o_corpo_no_hid(hid: Any, no_ar: ControleNoAr) -> type:
    class Aparelho(hid.Device):  # type: ignore[misc]
        def handle_get_report(self, pdu: bytes) -> None:
            resposta = no_ar.responder(pdu[1])
            if resposta is not None:
                no_ar.laco.voltas.call_later(resposta[1], self.devolver, pdu[0] & 0x03, resposta[0])

        def devolver(self, tipo: int, dados: bytes | None) -> None:
            if dados is None:
                no_ar.tentar(self.send_handshake_message, hid.Message.Handshake.ERR_INVALID_REPORT_ID)
            else:
                no_ar.tentar(self.send_control_data, tipo, dados)

        def handle_set_report(self, pdu: bytes) -> None:
            no_ar.ouvir("feature" if pdu[0] & 0x03 == 3 else "saida", pdu[1:])
            self.send_handshake_message(hid.Message.Handshake.SUCCESSFUL)

        def on_device_disconnection(self, reason: int) -> None:
            super().on_device_disconnection(reason)
            self.l2cap_ctrl_channel = self.l2cap_intr_channel = None

        def on_intr_pdu(self, pdu: bytes) -> None:
            if pdu[0] == SAIDA_NO_FIO:
                no_ar.ouvir("saida", pdu[1:])

    return Aparelho


class ControleNoAr:
    def __init__(self, laco: Laco, pasta: Path, lugar: int) -> None:
        self.laco, self.pasta, self.lugar = laco, pasta, lugar
        self.adaptador = ADAPTADORES[0]
        self.quem = CONTROLE
        self.aceita = True
        self.endereco = ""
        self.vinculos = 0
        self.descartados = 0
        self.vinculado_em: set[str] = set()
        self.corpo: ct.Corpo | None = None
        self.responder: ct.Responder = lambda _numero: None
        self.ouvir: ct.Ouvinte = lambda _tipo, _dados: None
        self.aparelho: Any = None
        self.hid: Any = None

    @property
    def caminho(self) -> str:
        return f"/org/bluez/{self.adaptador}/dev_{self.endereco.upper().replace(':', '_')}"

    @property
    def ligado(self) -> bool:
        return self.hid is not None and None not in (self.hid.connection, self.hid.l2cap_intr_channel)

    def o_sdp_lido(self, guardados: Path = GUARDADOS) -> str:
        achados = list(guardados.glob(f"*/cache/{self.endereco.upper()}"))
        if not achados or self.corpo is None:
            return "nada lido"
        lidos = do_guardado(achados[0].read_text(encoding="utf-8"))
        return ", ".join(diferencas(lidos, registros_do(self.corpo))) or "igual"

    async def nascer(self, corpo: ct.Corpo, onde: str) -> None:
        from bumble import device, hid, pairing, sdp
        from bumble.transport import open_transport

        no_ar, self.corpo = self, corpo

        class Vinculo(pairing.PairingDelegate):  # type: ignore[misc]
            async def accept(self) -> bool:
                return no_ar.aceita

            async def confirm(self, auto: bool = False) -> bool:
                return no_ar.aceita

        self.transporte = await open_transport(onde)
        self.aparelho = device.Device.from_config_with_hci(
            device.DeviceConfiguration(
                name=corpo.nome, class_of_device=CLASSE_DO_CONTROLE, le_enabled=False, classic_enabled=True,
                classic_sc_enabled=False, classic_smp_enabled=False, connectable=False, discoverable=False,
                keystore=f"JsonKeyStore:{self.pasta / f'chaves-{self.lugar}.json'}"),
            self.transporte.source, self.transporte.sink)
        self.aparelho.pairing_config_factory = lambda _c: pairing.PairingConfig(delegate=Vinculo())
        self.aparelho.sdp_service_records = {
            int.from_bytes(registro[ALCA][1:], "big"): [
                sdp.ServiceAttribute(n, sdp.DataElement.from_bytes(v)) for n, v in registro.items()]
            for registro in registros_do(corpo)}
        self.hid = o_corpo_no_hid(hid, self)(self.aparelho)
        self.aparelho.host.on("link_key", self._contar_o_vinculo)
        await self.aparelho.power_on()
        self.endereco = self.aparelho.public_address.to_string(False).lower()

    def _contar_o_vinculo(self, *_dados: Any) -> None:
        self.vinculos += 1

    async def _aparecer(self, visivel: bool, atende: bool) -> None:
        await self.aparelho.set_connectable(atende)
        await self.aparelho.set_discoverable(visivel)

    def chegar(self) -> None:
        if self.adaptador not in self.vinculado_em:
            self._parear()
        elif self.quem == COMPUTADOR:
            self.laco.fazer(self._aparecer(False, True))
            self._pedir(_bluez().conectar(self.caminho), "o Connect")
        else:
            host = _bluez().propriedade(f"/org/bluez/{self.adaptador}", "org.bluez.Adapter1", "Address")
            self.laco.fazer(self._chamar_o_computador(str(host)))
        esperar(lambda: self.ligado, PRAZO_DO_AR_S, "o canal de entrada")

    async def _chamar_o_computador(self, host: str) -> None:
        from bumble.core import PhysicalTransport

        ligacao = await self.aparelho.connect(host, transport=PhysicalTransport.BR_EDR, timeout=10.0)
        try:
            await ligacao.authenticate()
            await ligacao.encrypt()
            await self.hid.connect_control_channel()
            await self.hid.connect_interrupt_channel()
        except Exception as erro:
            raise RecusadoError(f"o computador recusou a volta: {type(erro).__name__}: {erro}") from erro

    @staticmethod
    def _pedir(escrita: Any, o_que: str, senao: type[RuntimeError] = RuntimeError) -> None:
        if not escrita.feita:
            raise senao(f"{o_que} não saiu: {escrita.erro} {escrita.mensagem}")

    def _parear(self) -> None:
        bluez, hci = _bluez(), f"/org/bluez/{self.adaptador}"
        self.laco.fazer(self._aparecer(True, True))
        try:
            self._pedir(bluez.filtrar_a_busca(hci, "bredr"), "o filtro da busca")
            self._pedir(bluez.comecar_busca(hci), "a busca")
            try:
                esperar(lambda: self.caminho in (bluez.caminhos() or ()), PRAZO_DO_AR_S, "o controle na busca")
            finally:
                bluez.parar_busca(hci)
            self._pedir(bluez.parear(self.caminho), "o Pair", RecusadoError)
            self.vinculado_em.add(self.adaptador)
            if not self.ligado:
                self._pedir(bluez.conectar(self.caminho), "o Connect")
        finally:
            self.laco.fazer(self._aparecer(False, True))

    def mandar(self, quadro: bytes) -> bool:
        if not self.ligado:
            return False
        self.laco.voltas.call_soon_threadsafe(self.tentar, self.hid.send_data, quadro)
        return True

    def tentar(self, mandar: Callable[..., None], *o_que: Any) -> None:
        try:
            mandar(*o_que)
        except Exception:
            self.descartados += 1

    def sair(self) -> None:
        if self.quem == COMPUTADOR and self.ligado:
            self._pedir(_bluez().desconectar(self.caminho), "o Disconnect")
        else:
            self.laco.fazer(self._desligar())
        esperar(lambda: not self.ligado and self.hid.connection is None, PRAZO_DO_AR_S, "a saída do controle")

    async def _desligar(self) -> None:
        ligacao = self.hid.connection
        if ligacao is not None:
            await ligacao.disconnect()

    def esquecer(self) -> None:
        self.laco.fazer(self.aparelho.keystore.delete_all())

    async def morrer(self) -> None:
        await self._desligar()
        await self.transporte.close()


class FioDoAr:
    def __init__(self, no_ar: ControleNoAr) -> None:
        self.no_ar = no_ar

    def ligar(self, corpo: ct.Corpo, endereco: str, porta: int, responder: ct.Responder, ouvir: ct.Ouvinte) -> None:
        self.no_ar.responder, self.no_ar.ouvir = responder, ouvir
        self.no_ar.chegar()

    def mandar(self, quadro: bytes) -> bool:
        return self.no_ar.mandar(quadro)

    def desligar(self) -> None:
        self.no_ar.sair()


class Eter:
    def __init__(self) -> None:
        self.no_ar: dict[int, ControleNoAr] = {}
        self._processos: list[subprocess.Popen[bytes]] = []
        self._pasta: Path | None = None
        self._laco: Laco | None = None

    @property
    def de_pe(self) -> bool:
        return self._pasta is not None

    def subir(self, saida: Path) -> None:
        ct.exigir_a_vm()
        if falta := o_que_falta():
            raise SemRadioError(falta)
        if self.de_pe:
            raise RuntimeError("o ar já subiu")
        self._pasta = Path(tempfile.mkdtemp(prefix="ar-", dir="/tmp"))
        _rodar("modprobe", "-a", *MODULOS_DO_KERNEL)
        self._calar_o_bluetoothd()
        self._abrir(saida / "btvirt.txt", str(RADIO / "bin" / "btvirt"), f"-l{len(ADAPTADORES)}", f"-s{self._pasta}")
        esperar((self._pasta / SOQUETE).exists, PRAZO_DO_AR_S, "o soquete do btvirt")
        esperar(lambda: all(Path("/sys/class/bluetooth", a).exists() for a in ADAPTADORES), PRAZO_DO_AR_S,
                 "os adaptadores emulados")
        self._abrir(saida / "btmon.txt", str(RADIO / "bin" / "btmon"), "-w", str(saida / "btmon.btsnoop"))
        self._trocar_o_bluetoothd()
        _rodar("systemctl", "unmask", "--runtime", UNIDADE)
        _rodar("systemctl", "start", UNIDADE)
        self._esperar_os_adaptadores()
        if str(RADIO / "python") not in sys.path:
            sys.path.append(str(RADIO / "python"))
        diario = logging.getLogger("bumble")
        diario.addHandler(logging.FileHandler(saida / "bumble.txt"))
        diario.propagate = False
        diario.setLevel(os.environ.get("BANCADA_AR_NIVEL", "INFO"))
        self._laco = Laco()

    @staticmethod
    def _calar_o_bluetoothd() -> None:
        _rodar("systemctl", "mask", "--runtime", "--now", UNIDADE)
        GUARDADOS.mkdir(exist_ok=True)
        if not GUARDADOS.is_mount():
            _rodar("mount", "-t", "tmpfs", "-o", "mode=700", "lar", str(GUARDADOS))
        for guardado in GUARDADOS.iterdir():
            shutil.rmtree(guardado)

    def _trocar_o_bluetoothd(self) -> None:
        shutil.copy2(RADIO / "bin" / "bluetoothd", BLUETOOTHD)
        pasta = Path("/run/systemd/system") / f"{UNIDADE}.d"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "bancada.conf").write_text(f"[Service]\nExecStart=\nExecStart={BLUETOOTHD}\n", encoding="utf-8")
        _rodar("systemctl", "daemon-reload")

    def _abrir(self, diario: Path, *comando: str) -> None:
        with diario.open("ab") as saida:
            self._processos.append(subprocess.Popen(comando, stdout=saida, stderr=saida, stdin=subprocess.DEVNULL))

    def _esperar_os_adaptadores(self) -> None:
        def prontos() -> bool:
            achados = {a.hci: a.ligado for a in _bluez().adaptadores() or ()}
            return all(achados.get(a) for a in ADAPTADORES)

        esperar(prontos, PRAZO_DO_AR_S, "o BlueZ com os dois adaptadores ligados")

    def nascer(self, lugar: int, corpo: ct.Corpo) -> ControleNoAr:
        if self._laco is None or self._pasta is None:
            raise RuntimeError("o ar não subiu: falta o ar.sobe")
        no_ar = self.no_ar[lugar] = ControleNoAr(self._laco, self._pasta, lugar)
        self._laco.fazer(no_ar.nascer(corpo, f"unix:{self._pasta / SOQUETE}"))
        return no_ar

    def reiniciar_o_bluetoothd(self) -> None:
        _rodar("systemctl", "restart", UNIDADE)
        self._esperar_os_adaptadores()

    def descer(self) -> None:
        if self._pasta is None:
            return
        try:
            if self._laco is not None:
                for no_ar in self.no_ar.values():
                    self._laco.fazer(no_ar.morrer())
        finally:
            self._recolher(self._pasta)

    def _recolher(self, pasta: Path) -> None:
        if self._laco is not None:
            self._laco.fechar()
        self.no_ar.clear()
        self._calar_o_bluetoothd()
        mortos = [Path(str(p.args[0])).name for p in self._processos if p.poll() is not None]  # type: ignore[index]
        for processo in reversed(self._processos):
            processo.terminate()
            processo.wait(timeout=5.0)
        self._processos.clear()
        shutil.rmtree(pasta, ignore_errors=True)
        self._pasta = self._laco = None
        if mortos:
            raise RuntimeError(f"caiu no meio do cenário: {', '.join(mortos)}")
