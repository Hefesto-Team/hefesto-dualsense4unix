from __future__ import annotations

import json
import re
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bancada import casa, som
from bancada.contrato import Cenario, Leitura, Passo
from bancada.controle import endereco_na_mesa

PONTE_SAIU = "som_radio_ponte_saiu"
PAUSA_REPOSTA = "som_radio_pausa_reposta"
DA_PONTE = {"ponte.repostos": "repostos", "ponte.quadros": "quadros_de_som"}
PERFIS = Path(".config/hefesto-dualsense4unix/profiles")
MAQUINA = PERFIS.parent / "maquina.json"


def da_ponte(texto: str, campo: str, endereco: str | None) -> int | None:
    if PONTE_SAIU not in texto or (endereco and f"uniq={endereco}" not in texto):
        return None
    achado = re.search(rf"\b{campo}=(\d+)", texto)
    return int(achado.group(1)) if achado else None


def os_fios(pid: str, raiz: Path = Path("/proc")) -> dict[int, str]:
    fios = {}
    for fio in (raiz / pid / "task").iterdir():
        try:
            fios[int(fio.name)] = (fio / "comm").read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            continue
    return fios


def no_da_haptica(nos: Sequence[str], endereco: str) -> str:
    from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho

    marca = f"HEFESTO{marca_do_aparelho(endereco)}"
    if not (achado := next((n for n in nos if marca in n), "")):
        raise RuntimeError("o controle do lugar não tem nó de háptica no servidor de som")
    return achado


def orfaos(fios: dict[int, str], pid: str) -> list[str]:
    from hefesto_dualsense4unix.daemon.lifecycle import fios_sem_dono

    return [frase for _, frase in fios_sem_dono(fios, int(pid))]


def acima_do_teto(fios: dict[int, str], pid: str, controles: int) -> list[str]:
    from hefesto_dualsense4unix.daemon.lifecycle import linha_do_teto_de_fios

    nivel, frase = linha_do_teto_de_fios(fios, int(pid), controles)
    return [frase] if nivel == "[WARN]" else []


def contados(fios: dict[int, str]) -> str:
    return ", ".join(f"{nome} {n}" for nome, n in Counter(re.sub(r"\d+$", "", f) for f in fios.values()).most_common())


class DoServico:
    canais = frozenset({"fios.sem_dono", "fios.acima_do_teto", "ponte.pausas", "radio.som_recusado", *DA_PONTE})
    no_compasso = frozenset(DA_PONTE)

    def __init__(self) -> None:
        self._casa = casa.OlhoDaCasa()
        self._ditos: list[str] = []
        self._controles = 0

    def comecar(self, cenario: Cenario) -> None:
        self._casa.comecar(cenario)
        self._controles = len(cenario.mesa)
        if cenario.nivel == "pousado":
            ultima = casa.rodar("journalctl", "-n", "1", "-o", "json", "--output-fields=MESSAGE", "--no-pager")
            self._casa._cursor = json.loads(ultima)["__CURSOR"]

    def ler(self, canal: str, em: int | None, desde: float) -> Sequence[Leitura]:
        if canal == "ponte.pausas":
            self._casa._andar()
            pausas = sum(PAUSA_REPOSTA in texto for _, texto in self._casa._linhas)
            return [Leitura(canal, em, pausas, time.monotonic())]
        if canal == "radio.som_recusado":
            if em is None:
                raise ValueError(f"{canal} pede o lugar em «em»")
            return [Leitura(canal, em, som.SomDoRadio(som.MESA.escritos(em, desde)).crc_errado, time.monotonic())]
        if canal.startswith("fios."):
            casa.exigir_a_vm()
            if (pid := casa.propriedades()["MainPID"]) == "0":
                return []
            fios = os_fios(pid)
            ditos = orfaos(fios, pid) if canal == "fios.sem_dono" else acima_do_teto(fios, pid, self._controles)
            self._ditos += [d for d in (*ditos, f"{len(fios)} fios: {contados(fios)}") if d not in self._ditos]
            return [Leitura(canal, em, len(ditos), time.monotonic())]
        self._casa._andar()
        endereco = None if em is None else endereco_na_mesa(em)
        return [Leitura(canal, em, valor, quando) for quando, texto in self._casa._linhas
                if quando >= desde and (valor := da_ponte(texto, DA_PONTE[canal], endereco)) is not None]

    def diario(self) -> str:
        return "\n".join(self._ditos)

    def parar(self) -> None:
        self._casa.parar()


class DoPar:
    gestos = frozenset({"voz.sai_do_radio", "perfil.grava", "computador.grava", "haptica.do_jogo", "tempo.passa"})

    def montar(self, cenario: Cenario) -> None:
        return

    def fazer(self, passo: Passo) -> None:
        casa.exigir_a_vm()
        if passo.faz == "perfil.grava":
            self._gravar(dict(passo.valores))
        elif passo.faz == "computador.grava":
            self._gravar_no_computador(passo.valores["por_lugar"])
        elif passo.faz == "tempo.passa":
            time.sleep(passo.por_s)
        elif passo.em is None:
            raise ValueError(f"{passo.faz} pede o lugar em «em»")
        elif passo.faz == "haptica.do_jogo":
            x = som.sinal("quatro", **{k: v for k, v in passo.valores.items() if k != "motores_s"})
            x[round(som.TAXA * passo.valores.get("motores_s", passo.valores["s"])):, 2:] = 0
            no = no_da_haptica(som.nos("sinks"), endereco_na_mesa(passo.em))
            som.MESA.toques.append((passo.em, {"sinal": "quatro", **passo.valores}, x, som.Toque(x, no, "jogo")))
            time.sleep(passo.por_s)
        elif (voz := som.MESA.vozes.pop(passo.em, None)) is not None:
            voz.desligar()

    def desmontar(self) -> None:
        return

    def _gravar(self, perfil: dict[str, Any]) -> None:
        por_lugar = perfil.pop("por_lugar", {})
        perfil.setdefault("match", {"type": "any"})
        perfil["controllers"] = {endereco_na_mesa(int(n)).replace(":", ""): v for n, v in por_lugar.items()}
        alvo = casa.LAR / PERFIS / f"{perfil['name'].lower()}.json"
        alvo.write_text(json.dumps(perfil, ensure_ascii=False), encoding="utf-8")
        casa.rodar("chown", f"{casa.QUEM}:", str(alvo))

    def _gravar_no_computador(self, por_lugar: dict[str, Any]) -> None:
        from bancada.controle import na_mesa

        mesa = na_mesa()
        if mesa is None:
            raise RuntimeError("computador.grava: nenhum controle na mesa")
        alvo = casa.LAR / MAQUINA
        cru = json.loads(alvo.read_text(encoding="utf-8"))
        controles = cru.setdefault("computador", {}).setdefault("controles", {})
        for lugar, secoes in por_lugar.items():
            controles.setdefault(mesa.controles[int(lugar)].endereco.replace(":", ""), {}).update(secoes)
        alvo.write_text(json.dumps(cru, ensure_ascii=False), encoding="utf-8")


ESTIMULOS = (DoPar,)
OBSERVADORES = (DoServico,)
