import contextlib
import inspect
import os

from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba


def _a_classe():
    for _, classe in inspect.getmembers(dba, inspect.isclass):
        parar = classe.__dict__.get("parar")
        if parar and "_descarregar_ou_deixar" in inspect.getsource(parar):
            return classe
    raise AssertionError("a classe do microfone por FIFO sumiu")


def test_o_modulo_sai_antes_do_descritor(monkeypatch):
    ordem = []
    leitura, escrita = os.pipe()
    os.close(leitura)
    alvo = object.__new__(_a_classe())
    alvo._fd = escrita
    alvo._module_id = "77"
    alvo._fifo = None
    alvo.nome = "de_mentira"
    alvo.runner = lambda comando: None
    monkeypatch.setattr(
        dba, "_descarregar_ou_deixar", lambda *a: ordem.append("modulo") or None)
    fechar = os.close
    monkeypatch.setattr(dba.os, "close", lambda fd: (ordem.append("descritor"), fechar(fd)))
    with contextlib.suppress(AttributeError):
        alvo.parar()
    assert ordem[:2] == ["modulo", "descritor"]
