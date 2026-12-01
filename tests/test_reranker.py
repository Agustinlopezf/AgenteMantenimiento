"""Re-ranker opcional: reordena candidatos del retriever (sin modelos: re-ranker simulado)."""

from __future__ import annotations

from troubleshooting_agent.config import load_settings
from troubleshooting_agent.retrieval.reranker import RetrieverConReranker, texto_para_rerank
from troubleshooting_agent.retrieval.store import Hit


def _hit(i, texto, seccion=None):
    return Hit(score=1.0 / (i + 1), payload={"chunk_id": f"c{i}", "texto": texto, "seccion": seccion})


class _Base:
    def __init__(self, hits):
        self.hits, self.pedidos = hits, []

    def buscar(self, pregunta, k, filtros=None):
        self.pedidos.append((pregunta, k, filtros))
        return self.hits[:k]


class _RerankerFalso:
    """Puntaje = cantidad de palabras de la consulta que aparecen en el texto."""
    nombre = "falso"

    def puntuar(self, consulta, textos):
        palabras = consulta.lower().split()
        return [float(sum(w in t.lower() for w in palabras)) for t in textos]


def test_reordena_y_corta_en_k():
    base = _Base([_hit(0, "Mantenimiento general"), _hit(1, "F5 OverVoltage bus DC alto"), _hit(2, "OverVoltage")])
    r = RetrieverConReranker(base, _RerankerFalso(), candidatos=20)
    hits = r.buscar("F5 OverVoltage", 2, {"clase_equipo": "variador_frecuencia"})
    assert [h.payload["chunk_id"] for h in hits] == ["c1", "c2"]
    assert hits[0].score == 2.0
    # pide al retriever base más candidatos que k, con los mismos filtros
    assert base.pedidos == [("F5 OverVoltage", 20, {"clase_equipo": "variador_frecuencia"})]


def test_empates_conservan_orden_original_y_sin_hits():
    base = _Base([_hit(0, "a"), _hit(1, "b")])
    assert [h.payload["chunk_id"] for h in RetrieverConReranker(base, _RerankerFalso()).buscar("zzz", 5)] == ["c0", "c1"]
    assert RetrieverConReranker(_Base([]), _RerankerFalso()).buscar("x", 3) == []


def test_texto_incluye_seccion():
    assert texto_para_rerank({"texto": "F5", "seccion": "Fault Codes"}) == "Fault Codes\nF5"
    assert texto_para_rerank({"texto": "F5"}) == "F5"


def test_reranker_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("RERANKER", raising=False)
    assert load_settings().reranker is None
    monkeypatch.setenv("RERANKER", "BAAI/bge-reranker-v2-m3")
    monkeypatch.setenv("RERANKER_CANDIDATOS", "30")
    s = load_settings()
    assert (s.reranker, s.reranker_candidatos) == ("BAAI/bge-reranker-v2-m3", 30)
