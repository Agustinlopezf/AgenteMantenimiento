"""Interfaz web (FastAPI): mismo circuito que la CLI, sin red, GPU ni Ollama."""

import pytest
from fastapi.testclient import TestClient

from test_hitl import CASOS, CHUNKS, PREGUNTA, PROPUESTA_OK, TAXONOMIA, LLMGuion, _retriever
from troubleshooting_agent.agent.equipo import IdentificadorEquipo
from troubleshooting_agent.agent.estado import abrir_checkpointer
from troubleshooting_agent.agent.graph import construir_grafo
from troubleshooting_agent.api.app import crear_app

DOCS = [{"doc_id": "demo", "clase_equipo": "variador_frecuencia", "fabricante": "Demo SA",
         "modelos": ["Drive 100", "Drive 200"]}]


@pytest.fixture
def cliente(tmp_path):
    def armar(propuestas=(PROPUESTA_OK,)):
        grafo = construir_grafo(
            _retriever(CHUNKS), LLMGuion([dict(p) for p in propuestas]), retriever_historial=_retriever(CASOS),
            identificador=IdentificadorEquipo(TAXONOMIA, DOCS),
            checkpointer=abrir_checkpointer(tmp_path / "estado.sqlite"), dir_ordenes=tmp_path / "ordenes",
        )
        return TestClient(crear_app(grafo, avisos=["modo de prueba"], info={"modelo": "guion"},
                                    identificador=IdentificadorEquipo(TAXONOMIA, DOCS)))
    return armar


def test_circuito_completo_pide_datos_aprueba_y_emite_orden(cliente):
    c = cliente()
    assert c.get("/api/estado").json() == {"modelo": "guion", "avisos": ["modo de prueba"]}

    r = c.post("/api/diagnosticos", json={"pregunta": "el variador paró por F5 OverVoltage"}).json()
    assert r["estado"] == "esperando_datos" and r["pausa"]["pregunta"]
    assert r["pausa"]["sugerencias"] == ["Drive 100", "Drive 200"]  # modelos de la clase, para hacer clic
    tid = r["thread_id"]
    assert [d["thread_id"] for d in c.get("/api/diagnosticos").json()] == [tid]

    r = c.post(f"/api/diagnosticos/{tid}/datos", json={"texto": "Drive 100"}).json()
    assert r["estado"] == "esperando_aprobacion"
    assert r["equipo"]["modelo"] == "Drive 100"
    assert r["respuesta"] and r["fuentes"] and r["evidencia"]
    assert r["pausa"]["puede_modificar"] and r["propuesta"]["verificaciones"]
    assert r["orden"] is None  # nada se ejecuta sin aprobación

    r = c.post(f"/api/diagnosticos/{tid}/aprobacion",
               json={"decision": "aprobar", "responsable": "J. Pérez", "comentario": "ok"}).json()
    assert r["estado"] == "cerrado" and r["cierre"] == "aprobado"
    assert r["orden"]["ot_id"].startswith("OT-") and "(SIMULADA)" in r["orden"]["texto"]
    assert c.get("/api/diagnosticos").json() == []
    assert c.get("/api/diagnosticos?todos=true").json()[0]["cierre"] == "aprobado"


def test_modificar_y_rechazar(cliente):
    c = cliente([PROPUESTA_OK, {**PROPUESTA_OK, "intervencion": "Instalar resistencia de frenado"}])
    tid = c.post("/api/diagnosticos", json={"pregunta": PREGUNTA}).json()["thread_id"]

    r = c.post(f"/api/diagnosticos/{tid}/aprobacion",
               json={"decision": "modificar", "responsable": "J. Pérez", "comentario": "agregar frenado"}).json()
    assert r["estado"] == "esperando_aprobacion" and r["propuesta"]["version"] == 2

    r = c.post(f"/api/diagnosticos/{tid}/aprobacion",
               json={"decision": "rechazar", "responsable": "J. Pérez", "comentario": "no aplica"}).json()
    assert r["cierre"] == "rechazado" and r["orden"] is None
    assert c.get(f"/api/diagnosticos/{tid}").json()["cierre"] == "rechazado"


def test_errores(cliente):
    c = cliente()
    assert c.get("/api/diagnosticos/no-existe").status_code == 404
    assert c.post("/api/diagnosticos", json={"pregunta": ""}).status_code == 422

    tid = c.post("/api/diagnosticos", json={"pregunta": PREGUNTA}).json()["thread_id"]  # espera aprobación
    assert c.post(f"/api/diagnosticos/{tid}/datos", json={"texto": "x"}).status_code == 409
    aprobacion = f"/api/diagnosticos/{tid}/aprobacion"
    assert c.post(aprobacion, json={"decision": "borrar", "responsable": "J"}).status_code == 422
    assert c.post(aprobacion, json={"decision": "modificar", "responsable": "J"}).status_code == 422
    assert c.post(aprobacion, json={"decision": "aprobar", "responsable": ""}).status_code == 422

    c.post(aprobacion, json={"decision": "rechazar", "responsable": "J"})
    assert c.post(aprobacion, json={"decision": "aprobar", "responsable": "J"}).status_code == 409
