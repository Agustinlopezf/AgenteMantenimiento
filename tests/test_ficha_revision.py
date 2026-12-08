"""Ficha de revisión: marca ✅/⚠ según la página esperada tenga los términos de la pregunta."""

from __future__ import annotations

import importlib.util

from troubleshooting_agent.config import REPO_ROOT

from conftest import _crear_pdf

_spec = importlib.util.spec_from_file_location("ficha_revision", REPO_ROOT / "scripts" / "ficha_revision.py")
ficha = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ficha)

PAGINAS = [
    "Indice general.",
    "Fault Codes. OverVoltage 5 DC bus voltage exceeded maximum value. Monitor the AC line.",
    "Parameters. Accel Time 1, Decel Time 1.",
]


def _catalogo():
    return {"documentos": [{
        "doc_id": "demo", "archivo": "demo.pdf", "distribucion": "publico", "indexar": True,
        "modelos": ["Modelo X"], "extraccion": {"metodo": "texto"},
        "secciones": [{"titulo": "Fallas", "paginas": [2, 2], "tipo_contenido": "codigos_falla"}],
    }]}


def _ficha(tmp_path, pagina_esperada):
    _crear_pdf(tmp_path / "raw" / "demo.pdf", PAGINAS)
    paginas = ficha.Paginas(_catalogo(), tmp_path / "raw")
    pregunta = {"id": "E-1", "pregunta": "El Modelo X para por F5 OverVoltage",
                "esperado": [{"doc_id": "demo", "paginas": [pagina_esperada, pagina_esperada]}]}
    return ficha.ficha_eval([pregunta], paginas, {"Modelo X"})


def test_terminos_de_pregunta_incluye_falla_numero():
    assert ficha.terminos_de_pregunta("dispara por sobrecarga, falla 7", set())[0] == "F7"
    assert ficha.terminos_de_pregunta("PowerFlex 700 con F5 OverVoltage", {"PowerFlex 700"}) == ["F5", "OverVoltage"]


def test_pagina_correcta_ok(tmp_path):
    md, cuenta = _ficha(tmp_path, 2)
    assert cuenta["ok"] == 1 and cuenta["aviso"] == 0
    assert "**OverVoltage**" in md


def test_pagina_corrida_avisa_y_sugiere_la_correcta(tmp_path):
    md, cuenta = _ficha(tmp_path, 3)
    assert cuenta["aviso"] == 1
    assert "faltan: F5, OverVoltage" in md
    assert "con los términos: 2" in md


def test_doc_sin_archivo_local(tmp_path):
    paginas = ficha.Paginas(_catalogo(), tmp_path / "vacio")
    _, cuenta = ficha.ficha_eval([{"id": "E-1", "pregunta": "F5", "esperado": [{"doc_id": "demo", "paginas": [2, 2]}]}],
                                 paginas, set())
    assert cuenta["sin_archivo"] == 1


def test_historial_encuentra_pagina_del_codigo(tmp_path):
    _crear_pdf(tmp_path / "raw" / "demo.pdf", PAGINAS)
    caso = {"id": "S-1", "modelo": "Modelo X", "codigo_falla": "F5 OverVoltage", "causa": "c", "solucion": "s"}
    md, cuenta = ficha.ficha_historial([caso], _catalogo(), ficha.Paginas(_catalogo(), tmp_path / "raw"))
    assert cuenta["con_pagina"] == 1
    assert "Aparece en: demo p. 2" in md
