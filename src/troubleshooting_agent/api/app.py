"""API web del agente. Usa el mismo grafo, estado (SQLite) y HITL que la CLI.

    uv run uvicorn troubleshooting_agent.api.app:app

Abrir http://127.0.0.1:8000. Un diagnóstico iniciado en la web se puede retomar desde
la CLI (--reanudar) y viceversa: comparten STATE_DB.
"""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from troubleshooting_agent.agent.estado import listar_diagnosticos
from troubleshooting_agent.agent.fidelidad import resumen_fidelidad
from troubleshooting_agent.agent.graph import estado_actual, iniciar, nuevo_thread_id, pendiente, reanudar

STATIC_DIR = Path(__file__).parent / "static"


class NuevaConsulta(BaseModel):
    pregunta: str = Field(min_length=1, max_length=2000)


class Datos(BaseModel):
    texto: str = Field(max_length=2000)


class Aprobacion(BaseModel):
    decision: Literal["aprobar", "modificar", "rechazar"]
    comentario: str = Field(default="", max_length=2000)
    responsable: str = Field(min_length=1, max_length=200)


def _evidencia(valores: dict[str, Any]) -> list[dict[str, Any]]:
    salida = []
    for h in valores.get("hits") or []:
        p = h.payload
        salida.append({"tipo": "manual", "cita": f"[{p['doc_id']}, p. {p['pagina_inicio']}]",
                       "titulo": p.get("titulo") or p["doc_id"], "detalle": p.get("seccion") or "",
                       "score": round(float(h.score), 3)})
    for h in valores.get("casos") or []:
        p = h.payload
        salida.append({"tipo": "historial", "cita": f"[historial, caso {p['caso_id']}]",
                       "titulo": p.get("sintoma") or "", "detalle": p.get("solucion") or "",
                       "score": round(float(h.score), 3)})
    for h in valores.get("web") or []:
        p = h.payload
        salida.append({"tipo": "web", "cita": f"[web, {p['web_id']}]", "titulo": p.get("titulo") or "",
                       "detalle": p.get("url") or "", "score": None})
    return salida


def _orden(valores: dict[str, Any]) -> dict[str, Any] | None:
    orden = valores.get("orden")
    if not orden:
        return None
    md = Path(orden["md"])
    return {**orden, "texto": md.read_text(encoding="utf-8") if md.is_file() else ""}


def vista(thread_id: str, valores: dict[str, Any], identificador: Any = None) -> dict[str, Any]:
    """Estado del diagnóstico en JSON para la página (sin objetos internos)."""
    pausa = pendiente(valores)
    if pausa is None:
        estado = "cerrado"
    else:
        estado = "esperando_datos" if pausa["tipo"] == "pedir_datos" else "esperando_aprobacion"
        pausa = {k: v for k, v in pausa.items() if k != "texto"}
        if pausa["tipo"] == "pedir_datos":  # respuestas posibles para hacer clic, sacadas del catálogo
            pausa["sugerencias"] = identificador.sugerencias(valores.get("equipo") or {}) if identificador else []
    fid = valores.get("fidelidad")
    return {
        "thread_id": thread_id,
        "pregunta": valores.get("pregunta", ""),
        "creado": valores.get("creado", ""),
        "estado": estado,
        "pausa": pausa,
        "equipo": valores.get("equipo"),
        "traza": valores.get("traza") or [],
        "respuesta": valores.get("respuesta", ""),
        "fuentes": valores.get("fuentes") or [],
        "evidencia": _evidencia(valores),
        "fidelidad": {"resumen": resumen_fidelidad(fid), "afirmaciones": fid.get("afirmaciones") or []} if fid else None,
        "propuesta": valores.get("propuesta"),
        "aprobacion": valores.get("aprobacion"),
        "cierre": valores.get("cierre"),
        "orden": _orden(valores),
        "avisos": valores.get("avisos") or [],
        "tiempos": valores.get("tiempos") or {},
    }


def crear_app(grafo: Any = None, avisos: list[str] | None = None, info: dict[str, Any] | None = None,
              identificador: Any = None) -> FastAPI:
    """Sin `grafo`, lo arma al arrancar desde la configuración (.env), igual que la CLI."""
    ctx: dict[str, Any] = {"grafo": grafo, "avisos": list(avisos or []), "info": dict(info or {}),
                           "identificador": identificador}
    lock = threading.Lock()  # una consulta a la vez: un solo LLM/GPU y un solo SQLite

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if ctx["grafo"] is None:
            from troubleshooting_agent.agent.equipo import IdentificadorEquipo
            from troubleshooting_agent.agent.graph import crear_agente
            from troubleshooting_agent.catalog import load_catalog
            from troubleshooting_agent.config import load_settings

            settings = load_settings()
            ctx["grafo"], ctx["avisos"] = crear_agente(settings)
            ctx["identificador"] = IdentificadorEquipo.desde_catalogo(load_catalog(settings.catalog_path), settings.corpus)
            ctx["info"] = {"modelo": settings.llm_model if settings.use_real_llm else "simulado",
                           "corpus": settings.corpus, "busqueda_web": settings.web_search}
        yield

    app = FastAPI(title="Agente de troubleshooting de mantenimiento", lifespan=lifespan)

    def _vista(thread_id: str, valores: dict[str, Any]) -> dict[str, Any]:
        return vista(thread_id, valores, ctx["identificador"])

    def _valores(thread_id: str) -> dict[str, Any]:
        valores = estado_actual(ctx["grafo"], thread_id)
        if valores is None:
            raise HTTPException(404, f"No existe el diagnóstico {thread_id!r}")
        return valores

    def _esperando(thread_id: str, tipo: str) -> dict[str, Any]:
        pausa = pendiente(_valores(thread_id))
        if pausa is None or pausa["tipo"] != tipo:
            actual = "cerrado" if pausa is None else pausa["tipo"]
            raise HTTPException(409, f"El diagnóstico no está esperando {tipo} (estado: {actual})")
        return pausa

    @app.get("/api/estado")
    def estado() -> dict[str, Any]:
        return {**ctx["info"], "avisos": ctx["avisos"]}

    @app.get("/api/diagnosticos")
    def listar(todos: bool = False) -> list[dict[str, Any]]:
        with lock:
            return listar_diagnosticos(ctx["grafo"], ctx["grafo"].checkpointer, solo_pendientes=not todos)

    @app.post("/api/diagnosticos")
    def crear(consulta: NuevaConsulta) -> dict[str, Any]:
        thread_id = nuevo_thread_id()
        with lock:
            return _vista(thread_id, iniciar(ctx["grafo"], consulta.pregunta.strip(), thread_id))

    @app.get("/api/diagnosticos/{thread_id}")
    def ver(thread_id: str) -> dict[str, Any]:
        with lock:
            return _vista(thread_id, _valores(thread_id))

    @app.post("/api/diagnosticos/{thread_id}/datos")
    def datos(thread_id: str, d: Datos) -> dict[str, Any]:
        with lock:
            _esperando(thread_id, "pedir_datos")
            return _vista(thread_id, reanudar(ctx["grafo"], d.texto.strip(), thread_id))

    @app.post("/api/diagnosticos/{thread_id}/aprobacion")
    def aprobar(thread_id: str, a: Aprobacion) -> dict[str, Any]:
        with lock:
            pausa = _esperando(thread_id, "aprobacion")
            if a.decision == "modificar" and not pausa["puede_modificar"]:
                raise HTTPException(422, "Ya no se puede modificar la propuesta: aprobar o rechazar")
            if a.decision == "modificar" and not a.comentario.strip():
                raise HTTPException(422, "Para modificar hay que indicar qué cambiar")
            return _vista(thread_id, reanudar(ctx["grafo"], a.model_dump(), thread_id))

    if (STATIC_DIR / "index.html").is_file():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    else:
        @app.get("/", response_class=HTMLResponse)
        def sin_frontend() -> str:
            return "<p>Falta compilar la interfaz: <code>cd frontend && npm install && npm run build</code></p>"

    return app


app = crear_app()
