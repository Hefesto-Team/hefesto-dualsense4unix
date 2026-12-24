from __future__ import annotations

import contextlib
import csv
import json
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from importlib import import_module
from pathlib import Path
from typing import Any

from bancada.contrato import RAIZ, Cenario, Leitura, Passo

LUZES = {"mesa.numeros": "luz.jogador", "mesa.mesmos_numeros": "luz.jogador",
         "mesa.cores": "luz.barra", "mesa.mesmas_cores": "luz.barra"}
PASTA = "mod-de="
CORES = RAIZ / "docs" / "data" / "cores-do-dualsense.csv"
SEM_COR = "sem cor"
TINTA_MINIMA = 8
NOMES_DO_RECEPTOR = ("Bancada", "2.4G Receiver")
TECLADO_HID = bytes.fromhex("05010906a1010507190029ff150026ff00750895088100c0")
REGRA_DO_RECEPTOR = 'SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="Bancada*", MODE="0644"\n'
BARRAMENTO = "unix:path=/run/dbus/system_bus_socket"
VOLTA_AO_AR_S = 1.0
REGRAS = Path("/run/udev/rules.d")
A_VISTA = "72-bancada-a-vista.rules"
REGRA_A_VISTA = "".join(f'KERNEL=="hidraw*", SUBSYSTEM=="hidraw", {de}, MODE:="0666"\n' for de in (
    'ATTRS{idVendor}=="054c"', 'KERNELS=="0005:054C:*"'))
QUEM_JOGA = frozenset({"steam", "steamwebhelper", "jogomentira"})
PAD_DO_PRODUTO = "02fe"
O_HEFESTO = frozenset({"hefesto_dualsense4unix"})
TELAS = frozenset({"mesa.acesas", "mesa.tela_na_cor", "mesa.fita_na_cor", "mesa.aros_na_cor", "mesa.listra_na_cor"})


def _olho() -> Any:
    return import_module("bancada.olhos")._CONTROLE


def as_luzes(olho: Any, canal: str, desde: float = 0.0) -> dict[int, Any]:
    vistas = {x.em: x.valor for x in olho.ler(canal, None, desde)}
    return {em: valor for em, valor in vistas.items() if em in olho.controles}


def os_plasticos(arquivo: Path = CORES) -> dict[tuple[int, int, int], str]:
    tom = import_module("hefesto_dualsense4unix.integrations.cor_do_plastico").tom_para_a_borda
    with arquivo.open(encoding="utf-8", newline="") as aberto:
        cascas = [x for x in csv.DictReader(aberto) if x["zona"] == "casca_esq"]
    pares = [(tom(x["hex"]).lstrip("#"), x["nome"]) for x in cascas]
    return {(int(h[:2], 16), int(h[2:4], 16), int(h[4:], 16)): nome for h, nome in reversed(pares) if h}


def as_tintas(foto: Any, caixa: tuple[int, int, int, int], plasticos: Mapping[Any, str]) -> list[str]:
    dados = foto.crop(caixa).tobytes()
    vistos = Counter(zip(dados[::3], dados[1::3], dados[2::3], strict=True))
    contas = Counter({nome: vistos[tom] for tom, nome in plasticos.items()})
    return [nome for nome, quantos in contas.most_common() if quantos >= TINTA_MINIMA] or [SEM_COR]


def as_acesas(pecas: Sequence[Mapping[str, Any]]) -> list[str]:
    return [f"{p['gesto']}: {p['texto']}" for p in pecas if p["ativa"] and p["gesto"]]


def ler_a_tela(canal: str, em: int | None, foto: Any, pecas: Sequence[Mapping[str, Any]],
               plasticos: Mapping[Any, str]) -> list[Any]:
    if canal == "mesa.tela_na_cor":
        return as_tintas(foto, (0, 0, *foto.size), plasticos)[:1]
    dele = [p for p in pecas if p["dono"] == f"p{em}"]

    def tintas(p: Mapping[str, Any], abaixo: int = 0) -> list[str]:
        alto = p["y"] + p["h"] + 1 if abaixo else p["y"] - 1
        return as_tintas(foto, (p["x"] - 1, alto, p["x"] + p["w"] + 1, p["y"] + p["h"] + 1 + abaixo), plasticos)

    if canal == "mesa.listra_na_cor":
        casas = [tintas(p, 9) for p in dele if p["tipo"] == "clica" and p["w"] == p["h"]]
        return [sorted(c) for c in casas if c != [SEM_COR]] or [[SEM_COR]]
    gesto = "player" if canal == "mesa.aros_na_cor" else "escolher-na-fita"
    lidas = [tintas(p)[0] for p in dele if p["gesto"] == gesto]
    return [lidas] if gesto == "player" else lidas[:1]


def as_luzes_do_computador() -> dict[str, tuple[Any, ...]]:
    luzes = import_module("hefesto_dualsense4unix.core.sysfs_leds").discover()
    return {quem: (no.get_rgb(), *(Path(p, "brightness").read_text(encoding="ascii").strip() for p in no.player_dirs))
            for quem, no in luzes.items() if not quem.startswith(PAD_DO_PRODUTO)}


def os_fisicos(raiz: Path = Path("/sys/class/hidraw")) -> set[str]:
    fichas = {x.name: (x / "device" / "uevent").read_text(encoding="utf-8").lower() for x in raiz.glob("hidraw*")}
    return {no for no, ficha in fichas.items() if "driver=playstation" in ficha
            and f"hid_uniq={PAD_DO_PRODUTO[:2]}:{PAD_DO_PRODUTO[2:]}" not in ficha}


def nas_maos_de(quem: frozenset[str], raiz: Path = Path("/proc")) -> set[str]:
    nas_maos: set[str] = set()
    for processo in raiz.glob("[0-9]*"):
        with contextlib.suppress(OSError):
            nome = (processo / "comm").read_text(encoding="utf-8").strip()
            if quem & {nome, *(processo / "cmdline").read_text(encoding="utf-8").split("\0")}:
                nas_maos |= {fd.readlink().name for fd in (processo / "fd").iterdir() if fd.is_symlink()}
    return nas_maos


def a_regra(nome: str, texto: str) -> None:
    import_module("bancada.som").exigir_a_vm()
    REGRAS.mkdir(parents=True, exist_ok=True)
    if texto:
        (REGRAS / nome).write_text(texto, encoding="ascii")
    else:
        (REGRAS / nome).unlink()
    subprocess.run(["udevadm", "control", "--reload"], check=True)


class OlhoDoComputador:
    gestos = frozenset({"computador.fisico_nasce_a_vista"})
    a_vista = False
    canais = frozenset({"computador.fisicos", "computador.fisicos_no_jogo", "computador.mesmas_luzes"})

    def comecar(self, cenario: Cenario) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if canal == "computador.mesmas_luzes":
            antes = _MEMORIA.computador
            valor = sum(antes.get(quem) == luz for quem, luz in as_luzes_do_computador().items())
        else:
            fisicos = os_fisicos()
            valor = len(fisicos if canal == "computador.fisicos" else fisicos & nas_maos_de(QUEM_JOGA))
        return (Leitura(canal, None, valor, time.monotonic()),)

    def fazer(self, passo: Passo) -> None:
        a_regra(A_VISTA, REGRA_A_VISTA)
        self.a_vista = True
        time.sleep(passo.por_s)

    def desmontar(self) -> None:
        if self.a_vista:
            self.a_vista = False
            a_regra(A_VISTA, "")

    parar = desmontar


class Memoria:
    def __init__(self) -> None:
        self.quando = 0.0
        self.computador: dict[str, tuple[Any, ...]] = {}
        self.luzes: dict[str, Mapping[int, Any]] = {}

    def guardar(self, olho: Any) -> None:
        self.luzes = {canal: as_luzes(olho, canal) for canal in set(LUZES.values())} if olho else {}
        self.computador = as_luzes_do_computador()
        self.quando = time.monotonic()


_MEMORIA = Memoria()


def interface_hid(numero: int, protocolo: int, ponto: int) -> bytes:
    return bytes((9, 4, numero, 0, 1, 3, 1, protocolo, 0, 9, 0x21, 0x11, 1, 0, 1, 0x22, len(TECLADO_HID), 0,
                  7, 5, 0x80 | ponto, 3, 8, 0, 10))


def descritores_do_receptor() -> bytes:
    faces = interface_hid(0, 1, 4) + interface_hid(1, 2, 5)
    return (bytes((18, 1, 0, 2, 0, 0, 0, 8, 0xAA, 0xAA, 0x01, 0, 0, 1, 1, 2, 0, 1))
            + bytes((9, 2, 9 + len(faces), 0, 2, 1, 0, 0xA0, 50)) + faces)


def porta_livre(estado: str, livre: str) -> int:
    linhas = [li.split() for li in estado.splitlines()[1:]]
    return max(int(c[1]) for c in linhas if c[0] == "hs" and c[2] == livre)


def o_receptor() -> Any:
    som = import_module("bancada.som")

    class Receptor(som.ServidorUsb):  # type: ignore[misc]
        def _completar(self, fim: float, seq: int, pedido: tuple[Any, ...], mic: list[bytes]) -> None:
            with self._cond:
                self._pedidos[seq] = pedido

        def plugar(self) -> None:
            som.exigir_a_vm()
            subprocess.run(["modprobe", "vhci_hcd"], check=True)
            self.porta = porta_livre((som.VHCI / "status").read_text(), som.PORTA_LIVRE)
            self.viva = True
            for alvo in (self._receber, self._entregar):
                threading.Thread(target=alvo, daemon=True).start()
            (som.VHCI / "attach").write_text(f"{self.porta} {self._deles.fileno()} {(1 << 16) | (self.porta + 1)} 2")

    receptor = Receptor(TECLADO_HID, NOMES_DO_RECEPTOR, (0xAAAA, 1),
                        lambda _n, volta: volta((None, 0.0)), lambda *_: None)
    receptor.descritores = descritores_do_receptor()
    return receptor


class DonoDoReceptor:
    gestos = frozenset({"receptor.chega", "receptor.sai", "receptor.segura", "receptor.solta"})
    canais = frozenset({"receptor.nos", "receptor.lido"})

    def __init__(self) -> None:
        self._receptor: Any = None

    def fazer(self, passo: Passo) -> None:
        if passo.faz == "receptor.chega":
            a_regra("99-bancada-receptor.rules", REGRA_DO_RECEPTOR)
            self._receptor = o_receptor()
            self._receptor.plugar()
        elif passo.faz == "receptor.sai":
            self.desmontar()
        else:
            tecla = 4 if passo.faz == "receptor.segura" else 0
            self._receptor._entrada(quadro=bytes((0, 0, tecla, 0, 0, 0, 0, 0)))
        time.sleep(passo.por_s)

    def comecar(self, cenario: Cenario) -> None:
        return None

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        nos = {x.parents[1].name for x in Path("/sys/class/input").glob("event*/device/name")
               if x.read_text(encoding="utf-8").startswith(NOMES_DO_RECEPTOR[0])}
        lidos = nos if canal == "receptor.nos" else nos & nas_maos_de(O_HEFESTO)
        return (Leitura(canal, None, len(lidos), time.monotonic()),)

    def desmontar(self) -> None:
        receptor, self._receptor = self._receptor, None
        if receptor is not None:
            receptor.desligar()

    parar = desmontar


def o_bluez(lugares: Sequence[int]) -> Any:
    if str(RAIZ) not in sys.path:
        sys.path.insert(0, str(RAIZ))
    bm, pecas = import_module("tests.unit.bluez_de_mentira"), import_module("bancada.controle")
    face, salas = bm.bd.APARELHO, (bm.HCI, f"{bm.HCI}1")

    class Bluez(bm.BluezParticular):  # type: ignore[misc]
        def _atender(self, conexao: Any, remetente: str, caminho: str, interface: str, metodo: str,
                     parametros: Any, invocacao: Any) -> None:
            super()._atender(conexao, remetente, caminho, interface, metodo, parametros, invocacao)
            if metodo == "RemoveDevice":
                self.esquecer(parametros.unpack()[0])
            elif metodo == "Connect" and interface == face:
                self._mudou(caminho, face, "Connected", True)

        def sinal(self, nome: str, tipo: str, valores: Any) -> None:
            self.bluez.conexao.emit_signal(None, "/", bm.bd.OBJETOS, nome, self.bluez.GLib.Variant(tipo, valores))

        def esquecer(self, no: str) -> None:
            ficha = self.mesa.pop(no, None)
            if ficha is None:
                return
            self.sinal("InterfacesRemoved", "(oas)", (no, [face]))
            ficha[face] |= {"Paired": False, "Bonded": False, "Trusted": False, "Connected": False}
            threading.Timer(VOLTA_AO_AR_S, self.voltar, (no, ficha)).start()

        def voltar(self, no: str, ficha: dict[str, dict[str, Any]]) -> None:
            self.mesa[no] = ficha
            self.sinal("InterfacesAdded", "(oa{sa{sv}})", (no, self._foto()[no]))

        def no_do_lugar(self, lugar: int) -> str:
            no = str(bm.no_de(pecas.endereco_do_lugar(lugar)))
            return no.replace(bm.HCI, salas[(pecas.PRIMEIRA_PORTA + lugar - 1) % 2])

        def pedir(self, lugar: int, rssi: int) -> None:
            if self.no_do_lugar(lugar) not in self.mesa:
                raise RuntimeError(f"o controle {lugar} saiu do BlueZ antes: {self.chamadas[-12:]}")
            for nome, valor in (("Connected", False), ("RSSI", rssi)):
                self._mudou(self.no_do_lugar(lugar), face, nome, valor)

        def ligar(self) -> None:
            self.endereco = BARRAMENTO
            self._subir_o_bluez("bluez-da-bancada")
            self.bt_agent = bm._Fio(self.endereco, "bt-agent-da-bancada")
            self._fios.append(self.bt_agent)
            self.bt_agent.exportar("/btagent", bm._XML_DO_AGENTE, self._atender_o_bt_agent)
            self._registrar_o_bt_agent()

    bluez = Bluez(RAIZ)
    adaptador = bluez.mesa[bm.HCI][bm.bd.ADAPTADOR]
    base = next(f[face] for f in bluez.mesa.values() if face in f)
    ligado = {"Paired": True, "Bonded": True, "Trusted": True, "Connected": True}
    bluez.mesa = {"/org/bluez": bluez.mesa["/org/bluez"], **{
        sala: {bm.bd.ADAPTADOR: {**adaptador, "Address": quem.upper(), "Alias": f"Sala {n}"}}
        for n, (sala, quem) in enumerate(zip(salas, pecas.ADAPTADORES, strict=True), 1)}, **{
        bluez.no_do_lugar(n): {face: {**base, **ligado, "Address": pecas.endereco_do_lugar(n).upper()}}
        for n in lugares}}
    return bluez


class DonoDoBluez:
    gestos = frozenset({"radio.sobe", "radio.pede_para_parear"})
    canais = frozenset({"radio.chamada", "radio.ligado"})
    vivo: Any = None
    lugares: tuple[int, ...] = ()

    def comecar(self, cenario: Cenario) -> None:
        DonoDoBluez.lugares = tuple(a.lugar for a in cenario.mesa if a.transporte == "radio")

    def fazer(self, passo: Passo) -> None:
        if passo.faz == "radio.sobe":
            import_module("bancada.som").exigir_a_vm()
            DonoDoBluez.vivo = o_bluez(self.lugares)
            self.vivo.ligar()
        else:
            self.vivo.pedir(passo.em, int(passo.valores.get("rssi", -48)))
            self.vivo.chamadas.clear()
        time.sleep(passo.por_s)

    def desmontar(self) -> None:
        vivo, DonoDoBluez.vivo = self.vivo, None
        if vivo is not None:
            vivo.__exit__()

    parar = desmontar

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if self.vivo is None:
            raise RuntimeError(f"{canal} quer o radio.sobe antes")
        agora = time.monotonic()
        if canal == "radio.chamada":
            return [Leitura(canal, None, metodo, agora) for *_quem, metodo in tuple(self.vivo.chamadas)]
        fichas = {n: self.vivo.mesa.get(self.vivo.no_do_lugar(n), {}) for n in self.lugares}
        ligados = {n: any(f.get("Paired") and f.get("Connected") for f in x.values()) for n, x in fichas.items()}
        return [Leitura(canal, n, ligado, agora) for n, ligado in ligados.items() if em in (None, n)]


class DonoDaMesa:
    gestos = frozenset({"mesa.guarda", "mesa.fichas"})

    def __init__(self) -> None:
        self._fichas: Any = None
        self._pousado = False

    def montar(self, cenario: Cenario) -> None:
        self._pousado = cenario.nivel == "pousado"
        _MEMORIA.luzes = {}

    def fazer(self, passo: Passo) -> None:
        if passo.faz == "mesa.guarda":
            _MEMORIA.guardar(None if self._pousado else _olho())
        else:
            self._pedir_mais(str(passo.valores["mais"]).replace(PASTA, f"{PASTA}{RAIZ}/"))
        time.sleep(passo.por_s)

    def _pedir_mais(self, mais: str) -> None:
        tela = import_module("bancada.tela")
        if tela.JANELA.processo is not None:
            raise RuntimeError("mesa.fichas vem antes do primeiro gesto da tela")
        self._fichas = self._fichas or tela.a_mesa_em_fichas
        de_antes = self._fichas
        tela.a_mesa_em_fichas = lambda mesa: f"{de_antes(mesa)},{mais}"

    def desmontar(self) -> None:
        _MEMORIA.luzes = {}
        if self._fichas is not None:
            import_module("bancada.tela").a_mesa_em_fichas = self._fichas
            self._fichas = None


class OlhoDaMesa:
    canais = frozenset(LUZES) | TELAS

    def comecar(self, cenario: Cenario) -> None:
        self._plasticos: Mapping[Any, str] = {}

    def _da_tela(self, canal: str, em: int | None) -> Sequence[Leitura]:
        pedido = {"faz": "tela.foto", "valores": {"nome": "mesa"}}
        foto = Path(import_module("bancada.tela").JANELA.pedir(pedido)["foto"])
        pecas = json.loads(foto.with_suffix(".json").read_text(encoding="utf-8"))
        if canal == "mesa.acesas":
            return tuple(Leitura(canal, None, x, time.monotonic()) for x in as_acesas(pecas))
        self._plasticos = self._plasticos or os_plasticos()
        with import_module("PIL.Image").open(foto) as aberta:
            lidos = ler_a_tela(canal, em, aberta.convert("RGB"), pecas, self._plasticos)
        return tuple(Leitura(canal, em, x, time.monotonic()) for x in lidos)

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if canal in TELAS:
            return self._da_tela(canal, em)
        luz = LUZES[canal]
        if ".mesm" not in canal:
            valor: Any = sorted(set(as_luzes(_olho(), luz).values()), key=str)
            valor = valor if canal == "mesa.numeros" else len(valor)
        elif not _MEMORIA.luzes:
            raise RuntimeError("falta o gesto mesa.guarda antes deste canal")
        else:
            antes = _MEMORIA.luzes[luz]
            valor = sorted(n for n, visto in as_luzes(_olho(), luz, _MEMORIA.quando).items()
                           if visto == antes.get(n))
        return (Leitura(canal, None, valor, time.monotonic()),)

    def parar(self) -> None:
        return None


ESTIMULOS = (DonoDaMesa, OlhoDoComputador, DonoDoReceptor, DonoDoBluez)
OBSERVADORES = (OlhoDaMesa, OlhoDoComputador, DonoDoReceptor, DonoDoBluez)
