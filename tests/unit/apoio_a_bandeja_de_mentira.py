from __future__ import annotations

from typing import Any


class _Item:
    def __init__(self, label: str = "") -> None:
        self._label = label
        self._handlers: list[tuple[str, Any, tuple[Any, ...]]] = []
        self.sensitive = True

    def set_label(self, texto: str) -> None:
        self._label = texto

    def get_label(self) -> str:
        return self._label

    def set_use_underline(self, _v: bool) -> None:
        pass

    def set_sensitive(self, v: bool) -> None:
        self.sensitive = v

    def connect(self, sinal: str, funcao: Any, *extra: Any) -> None:
        self._handlers.append((sinal, funcao, extra))

    def emitir(self, sinal: str = "activate") -> None:
        for nome, funcao, extra in list(self._handlers):
            if nome == sinal:
                funcao(self, *extra)


class _Radio(_Item):
    def __init__(self, label: str = "", group: _Radio | None = None) -> None:
        super().__init__(label)
        self._grupo: list[_Radio] = group._grupo if group is not None else []
        self._grupo.append(self)
        self._ativo = len(self._grupo) == 1

    def get_active(self) -> bool:
        return self._ativo

    def set_active(self, valor: bool) -> None:
        if valor == self._ativo:
            return
        if valor:
            for outro in self._grupo:
                if outro is not self and outro._ativo:
                    outro._ativo = False
                    outro.emitir()
        self._ativo = valor
        self.emitir()


class _Menu:
    def __init__(self) -> None:
        self.itens: list[Any] = []
        self._handlers: list[tuple[str, Any, tuple[Any, ...]]] = []

    def append(self, item: Any) -> None:
        self.itens.append(item)

    def remove(self, item: Any) -> None:
        if item in self.itens:
            self.itens.remove(item)

    def show_all(self) -> None:
        pass

    def connect(self, sinal: str, funcao: Any, *extra: Any) -> None:
        self._handlers.append((sinal, funcao, extra))

    def emitir(self, sinal: str) -> None:
        for nome, funcao, extra in list(self._handlers):
            if nome == sinal:
                funcao(self, *extra)


class _Separador(_Item):
    pass


class _Fabrica:
    def __call__(self, label: str = "", **_k: Any) -> _Item:
        return _Item(label)

    @staticmethod
    def new_with_label(label: str = "") -> _Item:
        return _Item(label)


class _Tela:
    def __init__(self, monitores: int) -> None:
        self.monitores = monitores

    def get_n_monitors(self) -> int:
        return self.monitores

    def connect(self, _sinal: str, _funcao: Any) -> int:
        return 1

    def disconnect(self, _escuta: int) -> None:
        pass


class _GdkDeMentira:
    def __init__(self, tela: _Tela | None) -> None:
        class _Display:
            @staticmethod
            def get_default() -> _Tela | None:
                return tela

        self.Display = _Display


class _GtkDeMentira:
    Menu = _Menu
    SeparatorMenuItem = _Separador
    MenuItem = _Fabrica()

    @staticmethod
    def RadioMenuItem(label: str = "", group: Any = None, **_k: Any) -> _Radio:  # noqa: N802
        return _Radio(label, group)
