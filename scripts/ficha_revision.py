"""Arma fichas en Markdown para revisar a mano el set de evaluación y el historial sintético.

    uv run python scripts/ficha_revision.py [--salida artifacts/revision]

- ficha_eval.md: por cada pregunta de data/eval/preguntas.jsonl, el texto de la página
  esperada (sacado del PDF) con los términos clave resaltados, una marca ✅/⚠ según
  aparezcan, otras páginas del mismo documento donde aparecen y el top-3 del retrieval
  (si existe artifacts/eval_retrieval.json).
- ficha_historial.md: por cada caso de fallas_sinteticas.jsonl, la página del manual
  del mismo modelo donde está su código de falla, al lado de la causa y la solución.

Sirve para marcar `revisado: true` (o corregir páginas) sin abrir los PDFs. Solo lee
documentos `publico` presentes en data/raw/.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from troubleshooting_agent.agent.fidelidad import _aparece, _norm, terminos_clave
from troubleshooting_agent.catalog import load_catalog, metadata_para_pagina, resolver_archivos
from troubleshooting_agent.config import REPO_ROOT, load_settings
from troubleshooting_agent.ingest.extract import extraer_paginas_pdf

_FALLA_NUMERO = re.compile(r"\b(?:falla|fallo|c[oó]digo(?: de falla)?|fault)\s+(\d{1,4})\b", re.I)
_CODIGO_FALLA = re.compile(r"^\s*F\s?-?\s?(\d{1,4})\s*(.*)$")
_MD_ESPECIALES = re.compile(r"([\\`*_<>#\[\]])")
MAX_CANDIDATAS = 12
TIPOS_FALLA = {"troubleshooting", "codigos_falla"}


class Paginas:
    """Texto por página física de los documentos públicos que estén en data/raw/ (con caché)."""

    def __init__(self, catalog: dict[str, Any], raw_dir: Path):
        self.docs = {d["doc_id"]: d for d in catalog["documentos"]}
        self.raw_dir = raw_dir
        self._cache: dict[str, dict[int, str] | None] = {}

    def de(self, doc_id: str) -> dict[int, str] | None:
        if doc_id not in self._cache:
            doc = self.docs.get(doc_id)
            archivos = resolver_archivos(doc, self.raw_dir) if doc and doc.get("distribucion") == "publico" else []
            if not archivos:
                self._cache[doc_id] = None
            else:
                paginas: dict[int, str] = {}
                for path, offset in archivos:
                    for n, texto in extraer_paginas_pdf(path):
                        paginas[n + offset] = texto
                self._cache[doc_id] = paginas
        return self._cache[doc_id]


def modelos_del_catalogo(catalog: dict[str, Any]) -> set[str]:
    return {m for d in catalog["documentos"] for m in d.get("modelos") or []}


def terminos_de_pregunta(pregunta: str, modelos: set[str]) -> list[str]:
    """Términos clave de la pregunta; "falla 7" cuenta como código F7."""
    terminos = [f"F{m[1]}" for m in _FALLA_NUMERO.finditer(pregunta)]
    for t in terminos_clave(_FALLA_NUMERO.sub(" ", pregunta), modelos):
        if t not in terminos:
            terminos.append(t)
    return terminos


def _es_codigo(termino: str) -> bool:
    return bool(re.fullmatch(r"F\d+", termino))


def _patron_estricto(termino: str) -> re.Pattern[str]:
    if _es_codigo(termino):
        return re.compile(rf"\bF\s?-?\s?{termino[1:]}\b", re.I)
    return re.compile(r"\s*".join(re.escape(p) for p in termino.split()), re.I)


def paginas_con(paginas: dict[int, str], terminos: list[str]) -> list[int]:
    """Páginas donde aparecen todos los términos. Si hay nombres (no solo códigos),
    se buscan los nombres; un código suelto se busca con la forma estricta "F5"."""
    nombres = [t for t in terminos if not _es_codigo(t)]
    buscar = nombres or terminos
    if not buscar:
        return []
    patrones = [_patron_estricto(t) for t in buscar]
    return [n for n, texto in sorted(paginas.items()) if all(p.search(texto) for p in patrones)]


def resaltar(texto: str, terminos: list[str]) -> str:
    texto = _MD_ESPACIOS(texto)
    for t in sorted(terminos, key=len, reverse=True):
        texto = _patron_estricto(t).sub(lambda m: f"**{m.group(0)}**", texto)
    return "\n".join(f"> {linea}" if linea else ">" for linea in texto.splitlines())


def _MD_ESPACIOS(texto: str) -> str:  # escapa Markdown para que el texto del PDF se lea literal
    return _MD_ESPECIALES.sub(r"\\\1", texto)


def chequear_pagina(texto: str, terminos: list[str]) -> tuple[str, list[str]]:
    """(marca, términos faltantes) de una página esperada."""
    if not terminos:
        return "ℹ️ sin términos clave: leer la página", []
    norm = _norm(texto)
    faltan = [t for t in terminos if not _aparece(t, norm)]
    return ("✅" if not faltan else "⚠️"), faltan


def _top3(retrieval: dict[str, Any] | None, qid: str) -> str | None:
    if not retrieval:
        return None
    for variante in ("router+pregunta", "hibrido+fallas"):
        for d in retrieval.get("detalle", []):
            if d.get("id") == qid and d.get("variante") == variante:
                rango = d.get("rango")
                return (f"{variante}: primer relevante en el puesto {rango if rango else '— (no está en el top 10)'}; "
                        f"top-3 {', '.join(d.get('top3') or [])}")
    return None


def ficha_eval(preguntas: list[dict[str, Any]], paginas: Paginas, modelos: set[str],
               retrieval: dict[str, Any] | None = None) -> tuple[str, dict[str, int]]:
    cuenta = {"ok": 0, "aviso": 0, "sin_terminos": 0, "sin_archivo": 0}
    partes = ["# Ficha de revisión del set de evaluación", "",
              "Por cada pregunta: la página esperada con los términos clave en **negrita**. "
              "✅ = todos los términos están en la página; ⚠️ = falta alguno (revisar si la página es la correcta "
              "o mirar las otras páginas donde aparecen). Al terminar, marcar `revisado: true` en "
              "`data/eval/preguntas.jsonl` o corregir `paginas`.", ""]
    for p in preguntas:
        terminos = terminos_de_pregunta(p["pregunta"], modelos)
        partes += [f"## {p['id']} · {p.get('tipo', '')} · {'revisada' if p.get('revisado') else 'sin revisar'}", "",
                   f"**Pregunta:** {p['pregunta']}", "",
                   f"**Términos clave:** {', '.join(terminos) if terminos else '(ninguno)'}", ""]
        top = _top3(retrieval, p["id"])
        if top:
            partes += [f"**Retrieval:** {top}", ""]
        for e in p.get("esperado", []):
            ini, fin = e["paginas"]
            textos = paginas.de(e["doc_id"])
            titulo = f"### Esperado: `{e['doc_id']}` p. {ini}" + (f"–{fin}" if fin != ini else "")
            if textos is None:
                cuenta["sin_archivo"] += 1
                partes += [titulo, "", "_Sin archivo local (no es público o falta en data/raw/)._", ""]
                continue
            rango = [n for n in range(ini, fin + 1)]
            texto = "\n\n".join(textos.get(n, "") for n in rango)
            marca, faltan = chequear_pagina(texto, terminos)
            clave = "ok" if marca == "✅" else ("sin_terminos" if marca.startswith("ℹ") else "aviso")
            cuenta[clave] += 1
            partes += [f"{titulo} — {marca}" + (f" (faltan: {', '.join(faltan)})" if faltan else ""), ""]
            otras = [n for n in paginas_con(textos, terminos) if not ini <= n <= fin]
            if otras:
                extra = f" … y {len(otras) - MAX_CANDIDATAS} más" if len(otras) > MAX_CANDIDATAS else ""
                partes += [f"Otras páginas de `{e['doc_id']}` con los términos: "
                           f"{', '.join(map(str, otras[:MAX_CANDIDATAS]))}{extra}", ""]
            for n in rango:
                partes += [f"**p. {n}**", "", resaltar(textos.get(n, "(página sin texto)"), terminos), ""]
    return "\n".join(partes), cuenta


def _codigo_y_nombre(codigo_falla: str | None) -> tuple[str | None, str | None]:
    if not codigo_falla:
        return None, None
    m = _CODIGO_FALLA.match(codigo_falla)
    if not m:
        return None, codigo_falla.strip() or None
    return f"F{m[1]}", (m[2].strip() or None)


def _fragmento(texto: str, patron: re.Pattern[str], ancho: int = 700) -> str:
    m = patron.search(texto)
    if not m:
        return texto[: 2 * ancho]
    ini = max(0, m.start() - ancho // 3)
    return ("…" if ini else "") + texto[ini: ini + ancho] + ("…" if ini + ancho < len(texto) else "")


def ficha_historial(casos: list[dict[str, Any]], catalog: dict[str, Any], paginas: Paginas) -> tuple[str, dict[str, int]]:
    cuenta = {"con_pagina": 0, "sin_pagina": 0, "sin_codigo": 0}
    manuales = [d for d in catalog["documentos"]
                if d.get("distribucion") == "publico" and d.get("indexar") and (d.get("extraccion") or {}).get("metodo") != "jsonl"]
    partes = ["# Ficha de revisión del historial sintético", "",
              "Por cada caso: la página del manual del mismo modelo donde aparece su código de falla. "
              "Revisar que la causa y la solución sean coherentes con lo que dice el fabricante.", ""]
    for c in casos:
        codigo, nombre = _codigo_y_nombre(c.get("codigo_falla"))
        partes += [f"## {c['id']} · {c.get('modelo', '')} · {c.get('codigo_falla') or 'sin código'}", "",
                   f"- **Síntoma:** {c.get('sintoma', '')}",
                   f"- **Causa:** {c.get('causa', '')}",
                   f"- **Solución:** {c.get('solucion', '')}", ""]
        docs = [d for d in manuales if c.get("modelo") in (d.get("modelos") or [])]
        if not codigo and not nombre:
            cuenta["sin_codigo"] += 1
            secciones = [f"`{d['doc_id']}` pp. {s['paginas'][0]}–{s['paginas'][1]} ({s.get('titulo', '')})"
                         for d in docs for s in d.get("secciones") or []
                         if s.get("tipo_contenido") in TIPOS_FALLA and s.get("paginas")]
            partes += ["Sin código de falla: comparar con las secciones de troubleshooting: "
                       + ("; ".join(secciones) if secciones else "(no hay secciones marcadas en el catálogo)"), ""]
            continue
        terminos = [t for t in (nombre, codigo) if t]
        encontrados: list[tuple[str, int, str]] = []
        for d in docs:
            textos = paginas.de(d["doc_id"])
            if not textos:
                continue
            for n in paginas_con(textos, terminos):
                encontrados.append((d["doc_id"], n, textos[n]))
        # primero las páginas de secciones de fallas; después el resto
        encontrados.sort(key=lambda x: (metadata_para_pagina(paginas.docs[x[0]], x[1]).get("tipo_contenido") not in TIPOS_FALLA, x[0], x[1]))
        if not encontrados:
            cuenta["sin_pagina"] += 1
            partes += [f"⚠️ No se encontró `{' / '.join(terminos)}` en los manuales locales de {c.get('modelo')}.", ""]
            continue
        cuenta["con_pagina"] += 1
        lista = ", ".join(f"{doc_id} p. {n}" for doc_id, n, _ in encontrados[:MAX_CANDIDATAS])
        partes += [f"Aparece en: {lista}" + (" …" if len(encontrados) > MAX_CANDIDATAS else ""), ""]
        patron = _patron_estricto(nombre or codigo)
        for doc_id, n, texto in encontrados[:2]:
            partes += [f"**{doc_id} p. {n}**", "", resaltar(_fragmento(texto, patron), terminos), ""]
    return "\n".join(partes), cuenta


def _leer_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f if linea.strip()]


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preguntas", type=Path, default=REPO_ROOT / "data" / "eval" / "preguntas.jsonl")
    parser.add_argument("--historial", type=Path, default=settings.catalog_dir / "fallas_sinteticas.jsonl")
    parser.add_argument("--retrieval", type=Path, default=REPO_ROOT / "artifacts" / "eval_retrieval.json")
    parser.add_argument("--salida", type=Path, default=REPO_ROOT / "artifacts" / "revision")
    args = parser.parse_args(argv)

    catalog = load_catalog(settings.catalog_path)
    paginas = Paginas(catalog, settings.raw_dir)
    retrieval = json.loads(args.retrieval.read_text(encoding="utf-8")) if args.retrieval.is_file() else None
    args.salida.mkdir(parents=True, exist_ok=True)

    md, cuenta = ficha_eval(_leer_jsonl(args.preguntas), paginas, modelos_del_catalogo(catalog), retrieval)
    (args.salida / "ficha_eval.md").write_text(md, encoding="utf-8")
    print(f"{args.salida / 'ficha_eval.md'}: ✅ {cuenta['ok']} · ⚠️ {cuenta['aviso']} · "
          f"sin términos {cuenta['sin_terminos']} · sin archivo {cuenta['sin_archivo']}")

    if args.historial.is_file():
        md, cuenta = ficha_historial(_leer_jsonl(args.historial), catalog, paginas)
        (args.salida / "ficha_historial.md").write_text(md, encoding="utf-8")
        print(f"{args.salida / 'ficha_historial.md'}: con página {cuenta['con_pagina']} · "
              f"sin página {cuenta['sin_pagina']} · sin código {cuenta['sin_codigo']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
