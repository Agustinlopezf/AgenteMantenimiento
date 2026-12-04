"""Cliente del servidor MCP de búsqueda web, con interfaz sincrónica para el grafo.

Levanta `servidor_mcp` como subproceso (stdio), llama a `buscar_web` y vuelve a filtrar
las URLs por la allowlist (no confía en el servidor). Si algo falla (sin red, el
servidor no arranca, timeout) devuelve un aviso en vez de una excepción: el agente
sigue con lo que tenga.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

from troubleshooting_agent.web.busqueda import filtrar_allowlist

TIMEOUT_S = 30.0


class ClienteWebMCP:
    def __init__(self, allowlist: list[str] | tuple[str, ...], servidor: Any = None, timeout_s: float = TIMEOUT_S):
        """`servidor`: None → subproceso stdio; un `MCPServer` → conexión en proceso (tests)."""
        self.allowlist = list(allowlist)
        self._servidor = servidor
        self.timeout_s = timeout_s

    def _destino(self) -> Any:
        if self._servidor is not None:
            return self._servidor
        from mcp import StdioServerParameters

        # El SDK de MCP solo pasa al subproceso unas pocas variables (HOME, PATH...); se pasa el
        # entorno completo para que el servidor vea WEB_SEARCH_ALLOWLIST y BRAVE_API_KEY exportadas.
        return StdioServerParameters(command=sys.executable, args=["-m", "troubleshooting_agent.web.servidor_mcp"],
                                     env=dict(os.environ))

    async def _llamar(self, consulta: str, max_resultados: int) -> dict[str, Any]:
        from mcp import Client

        async with Client(self._destino(), read_timeout_seconds=self.timeout_s) as cliente:
            r = await cliente.call_tool("buscar_web", {"consulta": consulta, "max_resultados": max_resultados})
        if r.is_error:
            texto = " ".join(getattr(c, "text", "") for c in r.content)
            raise RuntimeError(texto or "la tool devolvió error")
        datos = r.structured_content
        if not isinstance(datos, dict):
            texto = next((c.text for c in r.content if getattr(c, "text", None)), "{}")
            datos = json.loads(texto)
        return datos.get("result", datos) if "resultados" not in datos else datos

    def buscar(self, consulta: str, max_resultados: int = 5) -> dict[str, Any]:
        try:
            datos = asyncio.run(asyncio.wait_for(self._llamar(consulta, max_resultados), self.timeout_s))
        except Exception as e:
            return {"resultados": [], "avisos": [f"Búsqueda web no disponible ({type(e).__name__}: {e})."]}
        resultados = list(datos.get("resultados") or [])
        filtrados = filtrar_allowlist(resultados, self.allowlist)
        avisos = list(datos.get("avisos") or [])
        if len(filtrados) < len(resultados):
            avisos.append(f"Se descartaron {len(resultados) - len(filtrados)} resultado(s) fuera de la allowlist.")
        return {"resultados": filtrados, "avisos": avisos}
