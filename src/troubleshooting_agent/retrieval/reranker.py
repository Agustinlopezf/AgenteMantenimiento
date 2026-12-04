"""Re-ranker opcional (cross-encoder) sobre los candidatos del retriever.

Apagado por defecto (`RERANKER` vacío). Con `RERANKER=BAAI/bge-reranker-v2-m3` el
retriever trae `RERANKER_CANDIDATOS` fragmentos y el cross-encoder los reordena leyendo
pregunta y fragmento juntos; se devuelven los k mejores. Mismo contrato que
`Retriever.buscar`, así que `buscar_manual` (secciones de fallas, fusión de consultas)
no cambia.
"""

from __future__ import annotations

from typing import Any, Protocol

from troubleshooting_agent.retrieval.store import Filtros, Hit


class Reranker(Protocol):
    nombre: str

    def puntuar(self, consulta: str, textos: list[str]) -> list[float]: ...


def texto_para_rerank(payload: dict[str, Any]) -> str:
    seccion = payload.get("seccion")
    texto = str(payload.get("texto") or "")
    return f"{seccion}\n{texto}" if seccion else texto


class CrossEncoderReranker:
    """Cross-encoder de sentence-transformers (BGE reranker v2 m3 es multilingüe)."""

    def __init__(self, nombre: str, device: str = "auto", max_length: int = 512, batch_size: int = 16):
        import torch
        from sentence_transformers import CrossEncoder

        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        kwargs = {"model_kwargs": {"torch_dtype": torch.float16}} if device == "cuda" else {}
        self._modelo = CrossEncoder(nombre, device=device, max_length=max_length, **kwargs)
        self.nombre = nombre
        self.device = device
        self.batch_size = batch_size

    def puntuar(self, consulta: str, textos: list[str]) -> list[float]:
        if not textos:
            return []
        scores = self._modelo.predict([(consulta, t) for t in textos], batch_size=self.batch_size,
                                      show_progress_bar=False)
        return [float(s) for s in scores]


class RetrieverConReranker:
    """Envuelve un retriever: trae `candidatos` hits y devuelve los k mejores según el re-ranker."""

    def __init__(self, base: Any, reranker: Reranker, candidatos: int = 20):
        self.base, self.reranker, self.candidatos = base, reranker, candidatos

    def buscar(self, pregunta: str, k: int, filtros: Filtros | None = None) -> list[Hit]:
        hits = self.base.buscar(pregunta, max(k, self.candidatos), filtros)
        scores = self.reranker.puntuar(pregunta, [texto_para_rerank(h.payload) for h in hits])
        orden = sorted(range(len(hits)), key=lambda i: -scores[i])  # estable: empata → orden original
        return [Hit(score=scores[i], payload=hits[i].payload) for i in orden[:k]]
