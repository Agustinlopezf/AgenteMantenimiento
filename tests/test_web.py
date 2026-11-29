"""Búsqueda web opcional: allowlist, servidor/cliente MCP en proceso, router y grafo (sin red)."""

from __future__ import annotations

from troubleshooting_agent.agent import router
from troubleshooting_agent.agent.citas import CitaWeb, extraer_citas
from troubleshooting_agent.agent.equipo import Equipo, IdentificadorEquipo
from troubleshooting_agent.agent.graph import construir_grafo, iniciar
from troubleshooting_agent.agent.propuesta import SCHEMA_PROPUESTA
from troubleshooting_agent.config import load_settings
from troubleshooting_agent.web.busqueda import buscar_en_allowlist, filtrar_allowlist, host_permitido
from troubleshooting_agent.web.cliente import ClienteWebMCP
from troubleshooting_agent.web.servidor_mcp import crear_servidor

from test_hitl import CASOS, CHUNKS, DOCS, PREGUNTA, PROPUESTA_OK, TAXONOMIA, _retriever

ALLOW = ["rockwellautomation.com"]
CRUDOS = [
    {"title": "PowerFlex fault codes", "href": "https://www.rockwellautomation.com/kb/123", "body": "F5 OverVoltage bus"},
    {"title": "Falso", "href": "https://rockwellautomation.com.evil.io/x", "body": "x"},
    {"title": "Otro", "href": "https://evilrockwellautomation.com/x", "body": "x"},
    {"title": "FTP", "href": "ftp://rockwellautomation.com/x", "body": "x"},
]


def _backend(consulta, n):
    _backend.consultas.append(consulta)
    return CRUDOS


_backend.consultas = []


def test_host_permitido():
    assert host_permitido("https://rockwellautomation.com/a", ALLOW)
    assert host_permitido("https://literature.rockwellautomation.com/a", ALLOW)
    assert not host_permitido("https://rockwellautomation.com.evil.io/a", ALLOW)
    assert not host_permitido("https://evilrockwellautomation.com/a", ALLOW)
    assert not host_permitido("ftp://rockwellautomation.com/a", ALLOW)
    assert not host_permitido("no es url", ALLOW)
    assert filtrar_allowlist([{"url": "https://x.com"}, {"url": "https://rockwellautomation.com"}], ALLOW) == [
        {"url": "https://rockwellautomation.com"}]


def test_buscar_en_allowlist_usa_site_y_filtra():
    _backend.consultas.clear()
    r = buscar_en_allowlist("PowerFlex F5", ALLOW, 5, _backend)
    assert _backend.consultas == ["PowerFlex F5 site:rockwellautomation.com"]
    assert [x["url"] for x in r["resultados"]] == ["https://www.rockwellautomation.com/kb/123"]


def test_buscar_en_allowlist_error_es_aviso():
    def roto(q, n):
        raise ConnectionError("sin red")

    r = buscar_en_allowlist("x", ALLOW, 5, roto)
    assert r["resultados"] == [] and "sin red" in r["avisos"][0]


def test_cliente_mcp_en_proceso_y_refiltra():
    # el servidor permite un dominio más amplio que el cliente: el cliente no confía en el servidor
    servidor = crear_servidor(["rockwellautomation.com", "evil.io"], _backend)
    r = ClienteWebMCP(ALLOW, servidor=servidor).buscar("F5")
    assert [x["url"] for x in r["resultados"]] == ["https://www.rockwellautomation.com/kb/123"]
    assert any("fuera de la allowlist" in a for a in r["avisos"])


def test_cliente_mcp_falla_devuelve_aviso():
    class Roto:
        pass

    r = ClienteWebMCP(ALLOW, servidor=Roto()).buscar("F5")
    assert r["resultados"] == [] and r["avisos"][0].startswith("Búsqueda web no disponible")


def test_web_search_apagada_por_defecto(monkeypatch):
    monkeypatch.delenv("WEB_SEARCH", raising=False)
    assert load_settings().web_search is False


def test_cita_web():
    assert extraer_citas("según el sitio [web, W2]") == [CitaWeb("W2")]


def _ctx(web, consultas=()):
    eq = Equipo(clase_equipo="variador_frecuencia", modelo="Drive 100", en_corpus=True)
    return router.Contexto("F5", eq, list(consultas), 0, ["variador_frecuencia"], web=web)


def test_router_sin_web_no_ofrece_la_accion_y_la_guarda_la_descarta():
    assert router.BUSCAR_WEB not in _ctx(False).acciones
    assert router.BUSCAR_WEB in _ctx(True).acciones
    manual = [{"accion": "buscar_manual", "consulta": "F5", "resumen": "", "n": 1}]
    d = router.aplicar_guardas(router.Decision(router.BUSCAR_WEB, "x", consulta="F5"), _ctx(False, manual))
    assert d.accion != router.BUSCAR_WEB and "deshabilitada" in d.notas[0]


def test_router_web_solo_despues_del_manual_y_una_vez():
    d = router.aplicar_guardas(router.Decision(router.BUSCAR_WEB, "x", consulta="F5"), _ctx(True))
    assert d.accion == "buscar_historial" and "manual" in d.notas[0]
    manual = {"accion": "buscar_manual", "consulta": "F5", "resumen": "", "n": 1}
    d = router.aplicar_guardas(router.Decision(router.BUSCAR_WEB, "x", consulta="F5"), _ctx(True, [manual]))
    assert d.accion == router.BUSCAR_WEB
    web = {"accion": router.BUSCAR_WEB, "consulta": "F5", "resumen": "", "n": 1}
    d = router.aplicar_guardas(router.Decision(router.BUSCAR_WEB, "x", consulta="otra"), _ctx(True, [manual, web]))
    assert d.accion != router.BUSCAR_WEB


class LLMWeb:
    nombre, simulado = "guion-web", False

    def __init__(self):
        self.decisiones = ["buscar_manual", "buscar_web", "responder"]
        self.system_respuesta = ""

    def generar(self, system, user):
        self.system_respuesta = system
        return ("- Sobretensión del bus [demo, p. 81].\n"
                "## Fuente web (no verificada)\n- El sitio lista F5 OverVoltage [web, W1].")

    def generar_json(self, system, user, schema):
        if schema is SCHEMA_PROPUESTA:
            p = dict(PROPUESTA_OK)
            p["verificaciones"] = [*p["verificaciones"], {"accion": "Leer el artículo web", "cita": "[web, W1]"}]
            return p
        return {"accion": self.decisiones.pop(0), "motivo": "guion", "consulta": "Drive 100 F5 OverVoltage"}


def test_grafo_con_busqueda_web(tmp_path):
    llm = LLMWeb()
    servidor = crear_servidor(ALLOW, _backend)
    grafo = construir_grafo(
        _retriever(CHUNKS), llm, retriever_historial=_retriever(CASOS),
        identificador=IdentificadorEquipo(TAXONOMIA, DOCS), dir_ordenes=tmp_path / "ordenes",
        buscador_web=ClienteWebMCP(ALLOW, servidor=servidor).buscar,
    )
    r = iniciar(grafo, PREGUNTA, "t-web")
    assert [h.payload["url"] for h in r["web"]] == ["https://www.rockwellautomation.com/kb/123"]
    assert "RESULTADO WEB" in llm.system_respuesta
    assert CitaWeb("W1") in r["citas_validas"]
    assert any("resultado(s) web NO verificados" in a for a in r["avisos"])
    assert any("rockwellautomation.com/kb/123" in f for f in r["fuentes"])
    # la propuesta no puede apoyarse en la web: esa verificación se descarta
    citas_propuesta = [v["cita"] for v in r["propuesta"]["verificaciones"]]
    assert "[web, W1]" not in citas_propuesta


def test_grafo_sin_buscador_igual_que_antes(tmp_path):
    class SoloManual(LLMWeb):
        def __init__(self):
            super().__init__()
            self.decisiones = ["buscar_manual", "buscar_web", "responder", "responder"]

    llm = SoloManual()
    grafo = construir_grafo(
        _retriever(CHUNKS), llm, retriever_historial=_retriever(CASOS),
        identificador=IdentificadorEquipo(TAXONOMIA, DOCS), dir_ordenes=tmp_path / "ordenes",
    )
    r = iniciar(grafo, PREGUNTA, "t-sin-web")
    assert not r.get("web")
    assert "RESULTADO WEB" not in llm.system_respuesta


# --- Backend Brave Search (sin red: transporte httpx falso) ---

import httpx  # noqa: E402

from troubleshooting_agent.web.busqueda import BRAVE_URL, crear_backend_brave, elegir_backend  # noqa: E402

RESPUESTA_BRAVE = {"web": {"results": [
    {"title": "PowerFlex 525 <strong>fault</strong> codes", "url": "https://www.rockwellautomation.com/kb/525",
     "description": "F004 <strong>UnderVoltage</strong> &amp; bus"},
    {"title": "Afuera", "url": "https://foro.example.com/525", "description": "x"},
]}}


def _cliente_brave(status=200, cuerpo=RESPUESTA_BRAVE):
    pedidos = []

    def handler(request):
        pedidos.append(request)
        return httpx.Response(status, json=cuerpo)

    return httpx.Client(transport=httpx.MockTransport(handler)), pedidos


def test_brave_arma_pedido_y_limpia_html():
    cliente, pedidos = _cliente_brave()
    r = buscar_en_allowlist("PowerFlex 525 F004", ALLOW, 5, crear_backend_brave("clave-test", cliente))
    pedido = pedidos[0]
    assert str(pedido.url).startswith(BRAVE_URL)
    assert pedido.url.params["q"] == "PowerFlex 525 F004 site:rockwellautomation.com"
    assert pedido.url.params["count"] == "5"
    assert pedido.headers["X-Subscription-Token"] == "clave-test"
    assert r["resultados"] == [{"titulo": "PowerFlex 525 fault codes", "url": "https://www.rockwellautomation.com/kb/525",
                                "fragmento": "F004 UnderVoltage & bus", "dominio": "rockwellautomation.com"}]


def test_brave_clave_invalida_y_limite_son_avisos():
    for status, texto in ((401, "BRAVE_API_KEY"), (429, "límite")):
        cliente, _ = _cliente_brave(status, {"error": "x"})
        r = buscar_en_allowlist("PowerFlex", ALLOW, 5, crear_backend_brave("mala", cliente))
        assert r["resultados"] == []
        assert texto in r["avisos"][0]
        assert "mala" not in r["avisos"][0]  # la clave nunca aparece en los avisos


def test_elegir_backend_y_clave_fuera_del_repr(monkeypatch):
    assert elegir_backend(None)[1] == "DuckDuckGo"
    assert elegir_backend("k")[1] == "Brave Search API"
    monkeypatch.setenv("BRAVE_API_KEY", "secreta-123")
    s = load_settings()
    assert s.brave_api_key == "secreta-123"
    assert "secreta-123" not in repr(s)
