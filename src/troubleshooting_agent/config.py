"""Configuración vía variables de entorno (y `.env` en la raíz del repo).

Las variables ya definidas en el entorno tienen prioridad sobre el `.env`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_VALIDOS = ("demo", "completo")


def _ruta(valor: str) -> Path:
    """Rutas relativas se interpretan desde la raíz del repo, no desde el cwd."""
    path = Path(valor).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


def _bool(valor: str) -> bool:
    return valor.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


@dataclass(frozen=True)
class Settings:
    llm_model: str
    ollama_base_url: str
    use_real_llm: bool
    embedding_model: str
    use_qdrant: bool
    corpus: str
    web_search: bool
    web_search_allowlist: tuple[str, ...]
    data_dir: Path
    chunk_size: int
    chunk_overlap: int
    embedding_device: str
    index_dir: Path
    retrieval_k: int
    llm_num_ctx: int
    llm_temperature: float
    llm_think: bool
    retrieval_mode: str
    state_db: Path
    ordenes_dir: Path
    fidelidad_llm: bool
    brave_api_key: str | None = field(default=None, repr=False)  # nunca se imprime
    reranker: str | None = None  # modelo cross-encoder; None = sin re-ranker
    reranker_candidatos: int = 20

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def catalog_path(self) -> Path:
        return self.data_dir / "catalog" / "catalogo_documentos.json"

    @property
    def chunks_dir(self) -> Path:
        return self.data_dir / "chunks"

    @property
    def chunks_path(self) -> Path:
        return self.chunks_dir / "chunks.jsonl"

    @property
    def historial_chunks_path(self) -> Path:
        return self.chunks_dir / "historial.jsonl"

    @property
    def catalog_dir(self) -> Path:
        return self.data_dir / "catalog"

    @property
    def ocr_cache_dir(self) -> Path:
        return self.data_dir / "ocr_cache"


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or REPO_ROOT / ".env", override=False)
    env = os.environ.get

    corpus = env("CORPUS", "demo").strip().lower()
    if corpus not in CORPUS_VALIDOS:
        raise ValueError(f"CORPUS={corpus!r} no es válido; usar uno de {CORPUS_VALIDOS}")

    chunk_size = int(env("CHUNK_SIZE", "1200"))
    chunk_overlap = int(env("CHUNK_OVERLAP", "200"))
    if chunk_size <= 0 or not 0 <= chunk_overlap < chunk_size:
        raise ValueError("Se requiere CHUNK_SIZE > 0 y 0 <= CHUNK_OVERLAP < CHUNK_SIZE")

    allowlist = tuple(
        d.strip() for d in env("WEB_SEARCH_ALLOWLIST", "rockwellautomation.com").split(",") if d.strip()
    )

    retrieval_mode = env("RETRIEVAL_MODE", "hibrido").strip().lower()
    if retrieval_mode not in ("hibrido", "denso", "bm25"):
        raise ValueError(f"RETRIEVAL_MODE={retrieval_mode!r} no es válido; usar hibrido, denso o bm25")

    embedding_device = env("EMBEDDING_DEVICE", "auto").strip().lower()
    if embedding_device not in ("auto", "cuda", "cpu"):
        raise ValueError(f"EMBEDDING_DEVICE={embedding_device!r} no es válido; usar auto, cuda o cpu")

    return Settings(
        llm_model=env("LLM_MODEL", "qwen3.5:4b"),
        ollama_base_url=env("OLLAMA_BASE_URL", "http://localhost:11434"),
        use_real_llm=_bool(env("USE_REAL_LLM", "false")),
        embedding_model=env("EMBEDDING_MODEL", "BAAI/bge-m3"),
        use_qdrant=_bool(env("USE_QDRANT", "true")),
        corpus=corpus,
        web_search=_bool(env("WEB_SEARCH", "false")),
        web_search_allowlist=allowlist,
        data_dir=_ruta(env("DATA_DIR", "data")),
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        embedding_device=embedding_device,
        index_dir=_ruta(env("INDEX_DIR", "artifacts/index")),
        retrieval_k=int(env("RETRIEVAL_K", "6")),
        llm_num_ctx=int(env("LLM_NUM_CTX", "8192")),
        llm_temperature=float(env("LLM_TEMPERATURE", "0.2")),
        llm_think=_bool(env("LLM_THINK", "false")),
        retrieval_mode=retrieval_mode,
        state_db=_ruta(env("STATE_DB", "artifacts/estado/checkpoints.sqlite")),
        ordenes_dir=_ruta(env("ORDENES_DIR", "artifacts/ordenes")),
        fidelidad_llm=_bool(env("FIDELIDAD_LLM", "false")),
        brave_api_key=(env("BRAVE_API_KEY") or "").strip() or None,
        reranker=(env("RERANKER") or "").strip() or None,
        reranker_candidatos=int(env("RERANKER_CANDIDATOS", "20")),
    )
