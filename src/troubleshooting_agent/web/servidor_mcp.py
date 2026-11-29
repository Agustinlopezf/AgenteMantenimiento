"""Servidor MCP (stdio) con la tool `buscar_web`, restringida a WEB_SEARCH_ALLOWLIST.

    uv run python -m troubleshooting_agent.web.servidor_mcp

Lo levanta el agente como subproceso cuando WEB_SEARCH=true (ver cliente.py). También
se puede conectar desde cualquier cliente MCP.
"""

from __future__ import annotations

import logging
from typing import Any

from mcp.server.mcpserver import MCPServer

from troubleshooting_agent.config import load_settings
from troubleshooting_agent.web.busqueda import Backend, buscar_en_allowlist, elegir_backend

MAX_RESULTADOS = 10


def crear_servidor(allowlist: list[str] | tuple[str, ...], backend: Backend | None = None) -> MCPServer:
    servidor = MCPServer(
        "busqueda-web-restringida",
        instructions=f"Búsqueda web solo en: {', '.join(allowlist)}. Devuelve título, URL y fragmento; no abre páginas.",
    )

    @servidor.tool(description="Busca en la web solo dentro de los dominios permitidos. "
                               "Devuelve título, URL y fragmento de cada resultado.")
    def buscar_web(consulta: str, max_resultados: int = 5) -> dict[str, Any]:
        n = max(1, min(int(max_resultados), MAX_RESULTADOS))
        return buscar_en_allowlist(consulta, allowlist, n, backend)

    return servidor


def main() -> None:
    for nombre in ("ddgs", "primp", "httpx"):
        logging.getLogger(nombre).setLevel(logging.WARNING)
    settings = load_settings()
    backend, _ = elegir_backend(settings.brave_api_key)
    crear_servidor(settings.web_search_allowlist, backend).run("stdio")


if __name__ == "__main__":
    main()
