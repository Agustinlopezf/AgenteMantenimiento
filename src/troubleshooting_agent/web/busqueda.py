"""Búsqueda web restringida a una allowlist de dominios.

Devuelve título, URL y fragmento del buscador; no abre las páginas (muchos sitios de
fabricantes, como Rockwell, rechazan clientes que no son navegadores). Toda URL cuyo
host no sea un dominio permitido (o un subdominio suyo) se descarta.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlparse

# backend(consulta, max_resultados) -> [{"title", "href", "body"}] (formato de ddgs)
Backend = Callable[[str, int], list[dict[str, Any]]]


def host_permitido(url: str, allowlist: Iterable[str]) -> bool:
    """`www.rockwellautomation.com` sí; `rockwellautomation.com.evil.io` o `evilrockwellautomation.com` no."""
    try:
        partes = urlparse(url)
    except ValueError:
        return False
    if partes.scheme not in ("http", "https") or not partes.hostname:
        return False
    host = partes.hostname.lower().rstrip(".")
    for dominio in allowlist:
        d = dominio.lower().strip().lstrip(".").rstrip(".")
        if d and (host == d or host.endswith("." + d)):
            return True
    return False


def filtrar_allowlist(resultados: list[dict[str, Any]], allowlist: Iterable[str]) -> list[dict[str, Any]]:
    dominios = list(allowlist)
    return [r for r in resultados if host_permitido(str(r.get("url", "")), dominios)]


def backend_duckduckgo(consulta: str, max_resultados: int) -> list[dict[str, Any]]:
    from ddgs import DDGS  # import diferido: solo hace falta con WEB_SEARCH=true

    try:
        return DDGS(timeout=15).text(consulta, max_results=max_resultados, backend="duckduckgo")
    except Exception as e:
        if "No results" in str(e):  # DuckDuckGo también responde así cuando limita clientes automáticos
            return []
        raise


def buscar_en_allowlist(consulta: str, allowlist: Iterable[str], max_resultados: int = 5,
                        backend: Backend | None = None) -> dict[str, Any]:
    """Busca `consulta site:<dominio>` por cada dominio permitido y filtra por host.

    Devuelve {"resultados": [{titulo, url, fragmento, dominio}], "avisos": [...]}; los
    errores del buscador (sin red, límite de consultas) quedan como aviso.
    """
    backend = backend or backend_duckduckgo
    dominios = [d.strip() for d in allowlist if d.strip()]
    if not dominios:
        return {"resultados": [], "avisos": ["WEB_SEARCH_ALLOWLIST vacía: no se buscó en la web."]}
    resultados: list[dict[str, Any]] = []
    avisos: list[str] = []
    vistos: set[str] = set()
    for dominio in dominios:
        try:
            crudos = backend(f"{consulta} site:{dominio}", max_resultados)
        except Exception as e:  # red, rate limit, cambios del buscador
            avisos.append(f"Búsqueda web en {dominio} falló ({type(e).__name__}: {e}).")
            continue
        if not crudos:
            avisos.append(f"La búsqueda web en {dominio} no devolvió resultados (o el buscador limitó la consulta).")
        for r in crudos or []:
            url = str(r.get("href") or r.get("url") or "")
            if url in vistos or not host_permitido(url, [dominio]):
                continue
            vistos.add(url)
            resultados.append({"titulo": str(r.get("title") or "").strip(), "url": url,
                               "fragmento": str(r.get("body") or "").strip(), "dominio": dominio})
    return {"resultados": resultados[:max_resultados], "avisos": avisos}
