# Agente de troubleshooting de mantenimiento

Trabajo final — **AI Agent Developer (ITBA)**. Documento de entrega: [PDF](docs/TFI_Agente_Troubleshooting_Mantenimiento.pdf).

Agente que asiste en el diagnóstico de fallas de equipos industriales de oil & gas (variadores de frecuencia, controladores de pozo, motocompresores, top drive, BOP, instrumentación) a partir de manuales de fabricantes, instructivos internos e historial de fallas resueltas. Corre **100 % local** con modelos open source.

```
Técnico: "El variador de un pozo con AIB paró por falla de sobretensión en el bus DC"
Agente:  causas probables → verificaciones → acciones,
         con citas [doc_id, pág.] al manual y a casos previos similares
```

## Cómo probarlo (paso a paso, interfaz web)

Probado en Ubuntu 24.04 con GPU NVIDIA de 8 GB. Hace falta conexión a internet solo para la instalación y unos 10 GB libres en disco (modelo, embeddings y dependencias).

1. **Instalar uv y Ollama** (si no están):
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   curl -fsSL https://ollama.com/install.sh | sh
   ```
2. **Clonar el repositorio e instalar las dependencias:**
   ```bash
   git clone https://github.com/Agustinlopezf/AgenteMantenimiento.git
   cd AgenteMantenimiento
   uv sync
   ```
3. **Bajar el modelo de lenguaje** (~3,3 GB):
   ```bash
   ollama pull qwen3.5:4b
   ```
4. **Crear la configuración** (ya viene lista para usar el LLM local):
   ```bash
   cp .env.example .env
   ```
5. **Bajar los manuales públicos de los fabricantes:**
   ```bash
   uv run python scripts/descargar_manuales_publicos.py
   ```
   El manual de FLEXIM se descarga solo. **Rockwell bloquea las descargas automáticas** (HTTP 403): abrir estos 5 links con el navegador, guardar los PDF en `data/raw/` sin cambiarles el nombre y volver a correr el comando de arriba (los renombra y verifica el sha256):
   - https://literature.rockwellautomation.com/idc/groups/literature/documents/um/20b-um001_-en-p.pdf
   - https://literature.rockwellautomation.com/idc/groups/literature/documents/um/20b-um002_-es-p.pdf
   - https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/pflex-rm001_-en-e.pdf
   - https://literature.rockwellautomation.com/idc/groups/literature/documents/rm/750-rm002_-en-p.pdf
   - https://literature.rockwellautomation.com/idc/groups/literature/documents/pm/750-pm001_-en-p.pdf
6. **Procesar los manuales y armar el índice** (~3 min; la primera vez descarga el modelo de embeddings BGE-M3, ~2,3 GB):
   ```bash
   uv run python -m troubleshooting_agent.ingest
   uv run python -m troubleshooting_agent.retrieval.index
   ```
7. **Levantar la interfaz web** y abrir **http://127.0.0.1:8000** en el navegador:
   ```bash
   uv run uvicorn troubleshooting_agent.api.app:app
   ```
8. **Hacer un diagnóstico completo** (todo con clics, no hace falta conocer los equipos):
   1. Clic en el primer ejemplo, *"el variador del pozo para por falla F5, sobretensión en el bus"*, y en **Diagnosticar**. Cada paso del agente tarda entre 20 y 60 s.
   2. El agente pide el modelo, porque hay manuales de varios variadores: clic en **PowerFlex 755** y en **Responder**.
   3. Revisar el diagnóstico con sus citas (manual en azul, historial en violeta) y, a la derecha, la traza: qué decidió el agente en cada paso y por qué.
   4. En la propuesta de intervención, clic en el ejemplo de responsable y en **Modificar**; elegir uno de los cambios sugeridos y **Pedir nueva versión**: el agente rehace la propuesta.
   5. **Aprobar y emitir OT**: se muestra la orden de trabajo simulada (también queda en `artifacts/ordenes/`).
   6. Opcional: dejar un diagnóstico sin aprobar, cerrar el servidor (Ctrl+C), volver a levantarlo y retomarlo desde la columna *Pendientes*.

Notas:
- Si no hay GPU u Ollama, poner `USE_REAL_LLM=false` en `.env`: el agente funciona en modo simulado (decide con reglas y lo avisa en pantalla).
- Correr una sola instancia a la vez (web, CLI o evaluación): el índice local de Qdrant no admite dos procesos abiertos al mismo tiempo. `--pendientes` de la CLI sí se puede usar con la web abierta.
- Tests: `uv run pytest` (sin red, GPU ni Ollama).

## Integrantes

- Agustín Antonio López Fredes

## Problema

Cuando un equipo de campo para por una falla (un variador de frecuencia de un pozo, un motocompresor, un top drive), el técnico tiene que encontrar la causa en manuales de cientos de páginas, casi siempre en inglés, de distintos fabricantes, y en el historial de fallas de la empresa, que está en planillas. Buscar el código de falla correcto en el manual del modelo correcto lleva tiempo con el equipo parado, y lo que se resolvió antes en otro pozo no siempre se aprovecha. Un asistente genérico no sirve: inventa valores de parámetros y procedimientos, y en mantenimiento eso es un riesgo de seguridad.

## Usuario / destinatario

- **Técnico de mantenimiento** (electricista o instrumentista de campo): describe el síntoma en español y recibe causas probables, verificaciones y acciones con la página del manual que las respalda.
- **Responsable o supervisor de mantenimiento**: revisa la propuesta de intervención que arma el agente y la aprueba, la modifica o la rechaza antes de que se emita la orden de trabajo.

## Cómo funciona

1. **Catálogo** (`data/catalog/catalogo_documentos.json`): define qué documentos se indexan y con qué tags (clase de equipo, conjunto, fabricante, modelo, tipo de contenido, rangos de páginas por sección).
2. **Ingesta**: extracción de texto por página (OCR para escaneados), chunking por sección y herencia de metadatos documento → sección → chunk.
3. **Retrieval híbrido**: embeddings multilingües (BGE-M3) + BM25, fusión RRF y filtros por metadatos (clase, modelo y, si hay código de falla, prioridad a las secciones de troubleshooting). Medido con un set de preguntas con doc + página esperados.
4. **Agente (LangGraph)**: identifica el equipo y **decide** qué hacer en cada paso (buscar en el manual, buscar casos similares en el historial, pedir un dato al técnico o responder). Responde en español citando fuentes y chequea **por afirmación** que la página citada respalde lo que dice.
5. **Aprobación humana (HITL)**: arma una **propuesta de intervención** (seguridad, verificaciones con cita, intervención, escalamiento) y se detiene hasta que un responsable la **aprueba, modifica o rechaza**. Si se aprueba, emite una **orden de trabajo simulada**. El estado de cada diagnóstico persiste en SQLite: se puede dejar pendiente y retomar después.

## Arquitectura

Agente único (LangGraph) con un router que decide la próxima acción, tres tools de búsqueda, una skill de dominio, estado persistente y una pausa de aprobación humana.

```mermaid
flowchart TB
    T(["Técnico · Web / CLI"]) -->|síntoma en español| IE

    subgraph AG["Agente (grafo LangGraph)"]
        IE["identificar_equipo<br/>(catálogo: clase, modelo, código)"] --> D{"decidir<br/>router LLM + guardas"}
        D -->|tool| BM["buscar_manual"]
        D -->|tool| BH["buscar_historial"]
        D -.->|tool opcional| BW["buscar_web"]
        BM --> D
        BH --> D
        BW -.-> D
        D --> PD["pedir_datos<br/>⏸ pausa: dato faltante"]
        PD --> IE
        D --> R["responder<br/>citas + fidelidad por afirmación"]
        R --> P["proponer_intervencion"]
        P --> A{"aprobacion<br/>⏸ HITL: responsable"}
        A -->|modificar| P
        A -->|aprobar| OT["emitir_orden"]
        A -->|rechazar| FIN(["fin"])
    end

    SK[["Skill troubleshooting.md<br/>procedimiento · seguridad · escalamiento"]] -.-> D & R & P
    LLM[("Ollama · qwen3.5:4b")] -.-> D & R & P
    BM --> QM[("Qdrant: manuales<br/>BGE-M3 + BM25 · RRF")]
    BH --> QH[("Qdrant: historial de fallas")]
    BW -.-> MCP["Servidor MCP (stdio)<br/>allowlist de dominios"] -.-> BR["API Brave Search"]
    AG <--> DB[("SQLite<br/>checkpointer por thread_id")]
    OT --> ORD["artifacts/ordenes/<br/>OT simulada .md + .json"]
    CAT["Catálogo de documentos"] --> ING["Ingesta: PDF → chunks<br/>con metadatos"] --> QM
```

| Componente | Qué es en este proyecto | Dónde |
|---|---|---|
| **LLM** | qwen3.5:4b en Ollama, local. Decide la acción (JSON validado contra un esquema), redacta la respuesta y la propuesta. Sin Ollama, el agente avisa y sigue con reglas (modo simulado). | `agent/llm.py`, `agent/router.py` |
| **Tools** | `buscar_manual` (manuales del fabricante, filtrados por clase/modelo y priorizando las secciones de fallas), `buscar_historial` (fallas ya resueltas, colección separada), `buscar_web` (opcional, vía MCP). Cada resultado se convierte en evidencia citable. | `agent/tools.py` |
| **Decisión agéntica** | En cada paso el router elige entre buscar en el manual, buscar en el historial, pedir un dato o responder. Guardas: sin acciones repetidas, ≤ 2 pedidos de datos, ≤ 4 pasos; si el LLM falla o devuelve algo inválido, decide un router de reglas. La web y la CLI muestran la traza (acción, quién decidió y por qué). | `agent/router.py` |
| **Skill** | Procedimiento de troubleshooting, chequeos de seguridad y criterios de escalamiento, en Markdown. Cada sección se inyecta donde corresponde: procedimiento en el router, seguridad y escalamiento en la respuesta y en la propuesta. | `agent/skills/troubleshooting.md` |
| **Estado y memoria** | Estado del diagnóstico (equipo, evidencia, acciones hechas, propuesta y versiones) en un checkpointer SQLite por `thread_id`: un diagnóstico pausado se retoma en otra sesión (`--pendientes`, `--reanudar`). | `agent/estado.py` |
| **HITL** | La propuesta de intervención queda pendiente hasta que un responsable la aprueba, la modifica (se regenera con su indicación) o la rechaza. Solo si se aprueba se emite la orden de trabajo. | `agent/propuesta.py`, `agent/graph.py` (nodos `aprobacion`, `emitir_orden`) |
| **Integraciones externas** | Ollama (API HTTP local), Qdrant (base vectorial), SQLite, y la búsqueda web por un servidor MCP propio contra la API de Brave Search, restringida a una allowlist de dominios. | `web/` |
| **Interfaz** | App web (FastAPI + React) para el técnico y el responsable: consulta, pedido de datos, diagnóstico con citas, traza, propuesta con aprobar / modificar / rechazar y orden de trabajo. También una CLI con el mismo circuito. Las dos usan el mismo grafo y el mismo SQLite. | `api/`, `frontend/`, `agent/__main__.py` |
| **Validación** | Las citas se validan contra la evidencia recuperada; la fidelidad se chequea por afirmación; las verificaciones de la propuesta sin respaldo se descartan antes de mostrarla. | `agent/citas.py`, `agent/fidelidad.py` |

## Decisiones técnicas

- **Agente único y no multiagente.** El flujo es secuencial (identificar → buscar → responder → aprobar) y todas las decisiones comparten el mismo contexto: equipo, evidencia y propuesta. Repartirlo en varios agentes sumaría coordinación sin mejorar el diagnóstico.
- **LangGraph.** `interrupt()` y el checkpointer dan las dos pausas (dato faltante y aprobación) con estado persistente sin código propio de sesiones. El grafo explícito hace visible y testeable cada decisión.
- **Modelo local qwen3.5:4b.** Los manuales propietarios y el historial de la empresa no pueden salir de la máquina, así que nada se manda a APIs externas por defecto. El 4B entra en 8 GB de VRAM junto con los embeddings. Se midió el 9B como opción (ver Resultados): cita mejor, pero tarda ~50 % más y necesita más GPU.
- **Router con JSON validado en lugar de tool calling nativo.** Con un modelo de 4B, una salida estructurada con esquema y enum de acciones es más confiable que el tool calling libre. Además, permite aplicar guardas y un router de reglas de respaldo, de modo que el agente nunca se traba ni entra en bucle.
- **RAG sí, y con citas por página.** El conocimiento está en manuales de cientos de páginas que no entran en el contexto. En mantenimiento, una respuesta sin la página que la respalda no se puede verificar. Se eligió retrieval **híbrido** (BGE-M3 multilingüe + BM25 con RRF) porque las consultas están en español y los manuales en inglés, y los códigos de falla y los parámetros requieren coincidencia exacta. Se usa **filtrado por metadatos del catálogo** (clase, modelo, secciones de fallas), que fue lo que más mejoró el resultado. No se usa **re-ranker** porque se midió y empeora.
- **Historial como tool separada.** Un caso resuelto en otro pozo y la instrucción del fabricante tienen distinto peso: tenerlos en colecciones y tools separadas permite que el agente decida cuál consultar y que la respuesta los distinga.
- **Persistencia en SQLite.** Es un archivo local sin servidor, suficiente para un técnico y una sesión que se retoma después.
- **HITL sobre la propuesta de intervención, no sobre la respuesta.** La respuesta es informativa; lo que tiene consecuencias es intervenir el equipo. Por eso la pausa está antes de emitir la orden de trabajo, y la propuesta solo conserva verificaciones con respaldo en el manual o en el historial, nunca solo en la web.
- **Interfaz web con FastAPI + React, sin Node para usarla.** El técnico de campo no usa una terminal. La API expone el mismo circuito que la CLI (las dos pausas se resuelven con un POST) y la página se compila una vez con Vite y queda versionada dentro del paquete: uvicorn la sirve y no hace falta instalar Node. Escucha solo en `127.0.0.1` y atiende una consulta a la vez (un solo LLM y una sola GPU).
- **Búsqueda web opcional y apagada por defecto.** Rompe el "100 % local", así que se activa a propósito. Corre como servidor MCP para aislarla del agente, y el cliente vuelve a filtrar los dominios sin confiar en el servidor.

## Stack

Python 3.12 · uv · Ollama (Qwen 3.5) · LangGraph · FastAPI + uvicorn · React (Vite) · sentence-transformers (BGE-M3) · Qdrant · SQLite · MCP · PyMuPDF · OCRmyPDF/Tesseract · pytest

## Requisitos

- Linux (probado en Ubuntu 24.04)
- [uv](https://docs.astral.sh/uv/)
- [Ollama](https://ollama.com/)
- Tesseract + OCRmyPDF (solo para la ingesta de documentos escaneados):
  `sudo apt install tesseract-ocr tesseract-ocr-spa ocrmypdf`
- GPU NVIDIA recomendada, con driver **≥ 560** (CUDA 12.6+): en Linux `uv` instala torch `cu126` desde el índice de PyTorch. La configuración por defecto entra en **8 GB de VRAM**; sin GPU funciona más lento (embeddings en CPU) o en modo simulado.

## Instalación

```bash
git clone <repo>
cd <repo>
uv sync
ollama pull qwen3.5:4b
cp .env.example .env
```

## Configuración

Variables de entorno (en `.env`):

| Variable | Default | Descripción |
|---|---|---|
| `LLM_MODEL` | `qwen3.5:4b` | Modelo de Ollama. Opcional: `qwen3.5:9b` (ver Resultados; con 8 GB de VRAM, usar `EMBEDDING_DEVICE=cpu`). |
| `EMBEDDING_DEVICE` | `auto` | `auto` (GPU si hay), `cuda` o `cpu`. |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | |
| `USE_REAL_LLM` | `false` (`.env.example`: `true`) | `true` = usa Ollama; `false` = provider simulado (sin Ollama). |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | Debe ser el mismo al indexar y al consultar. |
| `USE_QDRANT` | `true` | `false` = vector store en memoria. |
| `RERANKER` | (vacío) | Cross-encoder opcional para reordenar los fragmentos de manuales (ej. `BAAI/bge-reranker-v2-m3`). Medido: en este corpus empeora (ver Resultados). `RERANKER_CANDIDATOS` (20) = cuántos reordena. |
| `WEB_SEARCH` | `false` | `true` = habilita la búsqueda web opcional (ver abajo). Con `false` nada sale de la máquina. |
| `WEB_SEARCH_ALLOWLIST` | `rockwellautomation.com` | Dominios permitidos para la búsqueda web (separados por coma). |
| `BRAVE_API_KEY` | (vacía) | Clave de la API de Brave Search para la búsqueda web. Sin clave se usa DuckDuckGo. |
| `CORPUS` | `demo` | `demo` = solo documentos públicos; `completo` = todo lo que tenga `indexar: true`. |
| `RETRIEVAL_MODE` | `hibrido` | `hibrido` (denso + BM25 con RRF), `denso` o `bm25`. |
| `STATE_DB` | `artifacts/estado/checkpoints.sqlite` | Estado persistente de los diagnósticos (checkpointer de LangGraph). |
| `ORDENES_DIR` | `artifacts/ordenes` | Órdenes de trabajo simuladas (`.json` + `.md`). |
| `FIDELIDAD_LLM` | `false` | `true` = además del chequeo léxico, un juez LLM revisa cada afirmación (más lento). |

## Datos

Los manuales **no están en el repositorio**. El catálogo (versionado) clasifica cada documento según si se puede distribuir:

| `distribucion` | Docs | Qué son | Cómo se obtienen |
|---|---|---|---|
| `publico` | 6 | Manuales PowerFlex (Rockwell) y FLEXIM FLUXUS F532WD | Descarga automática desde el sitio oficial del fabricante |
| `propietario` | 13 | NOV, Waukesha, Ariel, Agar, Murphy, API RP 53 | No se distribuyen (confidenciales o con copyright) |
| `interno_pae` | 3 | Instructivo SAM V2, historial de fallas, proyecto WEG | No se distribuyen (documentos de la empresa) |

### Corpus de demo (para reproducir)

```bash
uv run python scripts/descargar_manuales_publicos.py   # baja los 6 públicos a data/raw/ y verifica sha256
# en .env: CORPUS=demo
```

Algunos sitios rechazan las descargas automatizadas (Rockwell responde HTTP 403 a clientes que no son un navegador). En ese caso el script lista los links: bajá esos PDFs con el navegador, dejalos en `data/raw/` (con el nombre con que se descargan) y volvé a correr el script, que los renombra al nombre del catálogo y verifica el sha256. Si el sha256 no coincide, el fabricante publicó otra revisión y los números de página del set de evaluación pueden no corresponder.

Con `CORPUS=demo` la ingesta usa solo los documentos `publico`: alcanza para probar el agente de punta a punta con preguntas sobre variadores de frecuencia y caudalímetros. El corpus completo (motocompresores, perforación, pozos con SAM V2) se muestra en una demo en vivo.

### Corpus completo

Copiar los archivos en `data/raw/` (se permiten subcarpetas), con los nombres del campo `archivo` del catálogo, y usar `CORPUS=completo`.

Validar en ambos casos: `uv run python -m troubleshooting_agent.catalog validate`

Campos y taxonomía del catálogo: ver `convenciones` y `taxonomia` en [catalogo_documentos.json](data/catalog/catalogo_documentos.json).

## Ejecución y uso

```bash
uv run python -m troubleshooting_agent.catalog list         # qué documentos entran según CORPUS
uv run python -m troubleshooting_agent.ingest               # manuales → data/chunks/chunks.jsonl; historial → data/chunks/historial.jsonl
uv run python -m troubleshooting_agent.retrieval.index      # embeddings BGE-M3 + índices Qdrant local (manuales + historial)
uv run uvicorn troubleshooting_agent.api.app:app            # interfaz web → http://127.0.0.1:8000
uv run python -m troubleshooting_agent.agent "el PowerFlex 700 paró por F5 OverVoltage"   # una consulta (CLI)
uv run python -m troubleshooting_agent.agent --contexto     # modo interactivo, mostrando la evidencia
uv run python -m troubleshooting_agent.agent --pendientes   # diagnósticos pausados (esperando datos o aprobación)
uv run python -m troubleshooting_agent.agent --reanudar <thread_id>   # retomar uno (aunque sea en otra sesión)
uv run python scripts/evaluar_retrieval.py                  # denso vs BM25 vs híbrido → artifacts/eval_retrieval.json
uv run python scripts/evaluar_agente.py                     # agente de punta a punta + fidelidad → artifacts/eval_agente.json
uv run python scripts/ficha_revision.py                     # fichas para revisar a mano el set de eval y el historial → artifacts/revision/
uv run pytest                                               # tests (sin red, GPU ni Ollama)
```

Para usar el LLM real: `USE_REAL_LLM=true` en `.env` y Ollama corriendo con el modelo de `LLM_MODEL`. Si Ollama no responde o falta el modelo, el agente avisa y responde en modo simulado (lista los fragmentos recuperados con su cita). La primera indexación descarga BGE-M3 (~2,3 GB) en la cache de Hugging Face.

### Interfaz web

```bash
uv run uvicorn troubleshooting_agent.api.app:app     # → http://127.0.0.1:8000
```

Desde el navegador se hace el circuito completo: describir el síntoma, contestar si el agente pide un dato, ver el diagnóstico con sus citas, la fidelidad por afirmación, la evidencia y la traza de decisiones, y aprobar, modificar o rechazar la propuesta indicando el responsable. Para quien no conoce los equipos, la página ofrece ejemplos para hacer clic: consultas iniciales, los modelos con manual disponible cuando el agente pide el modelo (salen del catálogo) y textos de ejemplo para el responsable. Si se aprueba, se muestra la orden de trabajo simulada. La columna izquierda lista los diagnósticos pendientes para retomarlos. Usa la misma configuración (`.env`) y el mismo estado que la CLI: un diagnóstico empezado en la web se puede retomar con `--reanudar` y viceversa.

La API también se puede usar sola (documentación interactiva en http://127.0.0.1:8000/docs):

| Método y ruta | Qué hace |
|---|---|
| `POST /api/diagnosticos` `{pregunta}` | Inicia un diagnóstico; corre hasta la primera pausa o hasta el final |
| `POST /api/diagnosticos/{id}/datos` `{texto}` | Responde el pedido de datos |
| `POST /api/diagnosticos/{id}/aprobacion` `{decision, comentario, responsable}` | `aprobar`, `modificar` o `rechazar` la propuesta |
| `GET /api/diagnosticos[?todos=true]` | Diagnósticos pendientes (o todos) |
| `GET /api/diagnosticos/{id}` | Estado completo de un diagnóstico |

Responde 404 si el diagnóstico no existe, 409 si se contesta algo que no está esperando (por ejemplo, aprobar mientras espera un dato) y 422 si la decisión no es válida.

La página ya está compilada en `src/troubleshooting_agent/api/static/`. Solo para modificarla hace falta Node ≥ 18: `cd frontend && npm install && npm run build` (o `npm run dev`, con la API corriendo en el puerto 8000).

### Guion de demo (circuito completo con aprobación humana)

Funciona también sin Ollama (`USE_REAL_LLM=false`): el router decide con reglas y la propuesta se arma con reglas.

```bash
# 1. Consulta incompleta: el agente pide el modelo, busca y arma la propuesta
uv run python -m troubleshooting_agent.agent "el variador del pozo para por sobretensión en el bus"
#    ❓ Para seguir necesito: el modelo exacto del equipo.
#    » PowerFlex 755, código F5
#    ... traza de decisiones, diagnóstico con citas, fidelidad por afirmación ...
#    ══ PROPUESTA DE INTERVENCIÓN · pendiente de aprobación ══
#    [a]probar / [m]odificar / [r]echazar / [p]ausar » m
#    ¿Qué hay que cambiar? » agregar medir la tensión de línea antes de tocar parámetros
#    Responsable que decide » J. Pérez
#    ... propuesta v2 con el cambio ...
#    [a]probar / [m]odificar / [r]echazar / [p]ausar » p        ← queda pendiente en SQLite

# 2. Otra sesión (o después de cerrar la terminal)
uv run python -m troubleshooting_agent.agent --pendientes
#    576e71132ca1  2026-11-21T11:53  esperando aprobación   el variador del pozo para por ...
uv run python -m troubleshooting_agent.agent --reanudar 576e71132ca1 --responsable "Supervisor"
#    » a
#    Comentario (opcional) »
#    ✔ Propuesta aprobada. Orden de trabajo simulada OT-20261121-115512-576e7113:
#      artifacts/ordenes/OT-20261121-115512-576e7113.md
```

Pedir un dato faltante es parte del comportamiento del agente; la **aprobación** es la intervención humana: nada se "ejecuta" (no se emite la OT) sin que un responsable apruebe. Las verificaciones de la propuesta cuya cita no se recuperó, o cuyos códigos / parámetros / valores no aparecen en la página citada, se descartan antes de mostrarla.

El agente muestra su traza: qué equipo identificó y, en cada paso, qué acción decidió (`buscar_historial`, `buscar_manual`, `pedir_datos` o `responder`; `buscar_web` si está habilitada), quién la decidió (LLM, reglas o guarda) y por qué. Si falta un dato (por ejemplo, el modelo), pregunta en la terminal y continúa con la respuesta. En modo simulado decide con reglas. Ejemplos de corridas en [`artifacts/hito2_respuestas.md`](artifacts/hito2_respuestas.md).

Con `CORPUS=demo` el historial de fallas es **sintético** (`data/catalog/fallas_sinteticas.jsonl`, 24 casos sobre los equipos del corpus demo): no son eventos reales.

> Opcionales no implementados: OCR (`--ocr`), DOCX/XLSX reales y lectura de planos.

### Búsqueda web (opcional, apagada por defecto)

Con `WEB_SEARCH=true` el router tiene una acción más, `buscar_web`, como último recurso: solo después de consultar el manual y una vez por caso (el router de reglas nunca la elige). La tool vive en un **servidor MCP** propio (`troubleshooting_agent.web.servidor_mcp`, stdio) que el agente levanta como subproceso; también se puede conectar desde cualquier cliente MCP:

```bash
uv run python -m troubleshooting_agent.web.servidor_mcp     # servidor MCP stdio con la tool buscar_web
```

- Busca con `site:<dominio>` por cada dominio de `WEB_SEARCH_ALLOWLIST` y **descarta toda URL de otro dominio**; el cliente vuelve a filtrar (no confía en el servidor).
- Buscador: la **API de Brave Search** si está definida `BRAVE_API_KEY` (se saca en https://api-dashboard.search.brave.com y va en `.env`, nunca en el repo); sin clave, DuckDuckGo, que en la práctica bloquea las consultas automáticas.
- Devuelve título, URL y el resumen del buscador; **no abre las páginas** (Rockwell rechaza clientes que no son navegadores).
- **Qué sale de la máquina:** solo el texto de la consulta de búsqueda (modelo + código o síntoma), nunca documentos ni el historial.
- En la respuesta, los resultados se citan `[web, W1]` en una sección aparte "Fuente web (no verificada)", con aviso al técnico. **No pueden respaldar una verificación de la propuesta de intervención** (se descartan al validarla).
- Sin red, o si el buscador limita la consulta, la tool devuelve un aviso y el agente sigue con el manual y el historial.

## Estructura

```
scripts/
  descargar_manuales_publicos.py
  evaluar_retrieval.py, evaluar_agente.py
  ficha_revision.py   fichas para revisar el set de evaluación y el historial sintético
data/
  raw/          manuales originales (no versionado)
  catalog/      catálogo de documentos + historial de fallas
  ocr_cache/    PDFs con capa OCR (no versionado)
  chunks/       chunks generados (no versionado)
src/troubleshooting_agent/
  catalog.py    validación y herencia de metadatos
  ingest/       extracción, OCR, chunking
  retrieval/    embeddings, Qdrant, BM25, RRF, re-ranker opcional
  web/          búsqueda web restringida a una allowlist (servidor + cliente MCP), opcional
  agent/        grafo LangGraph, router, tools, identificación de equipo, citas,
                fidelidad por afirmación, propuesta + orden de trabajo, estado (SQLite), CLI
    skills/     skill de troubleshooting (procedimiento, seguridad, escalamiento)
  api/          API web (FastAPI) + página compilada (static/)
frontend/       código fuente de la página (React + Vite); solo hace falta para modificarla
tests/
data/eval/       preguntas de evaluación con doc + página esperados
artifacts/      reportes de evaluación; estado/ y ordenes/ (locales, no versionados)
```

## Estado

- [x] Catálogo de documentos y taxonomía de tags
- [x] Historial de fallas SAM V2 en JSONL
- [x] Corpus de demo con manuales públicos (script de descarga)
- [x] Ingesta de PDFs con texto (OCR pendiente, opcional)
- [x] Historial de fallas sintético + tool de búsqueda separada
- [x] Agente LangGraph que decide qué fuente consultar y pide datos faltantes (hito 2)
- [x] Aprobación humana (HITL) con orden de trabajo simulada + estado persistente en SQLite (hito 3)
- [x] Índice híbrido (BM25 + RRF) medido contra denso; re-ranker no incorporado (ver Resultados)
- [x] Fidelidad por afirmación (chequeo léxico + juez LLM opcional)
- [x] Evaluación: 20 preguntas con doc + página esperados, revisadas contra los manuales
- [x] Búsqueda web restringida a una allowlist, vía MCP (opcional, apagada por defecto)
- [x] Interfaz web (FastAPI + React) con el circuito completo, además de la CLI
- [ ] OCR de escaneados y corpus completo (opcional)

## Evaluación y resultados (corpus demo)

Set de evaluación: 20 preguntas de troubleshooting sobre los manuales públicos (PowerFlex 700 / 750, FLUXUS F532WD) con documento y página esperados (`data/eval/preguntas.jsonl`). Se revisaron una por una contra el texto de cada página (`scripts/ficha_revision.py`): ninguna página esperada estaba mal, pero se agregó la página equivalente del manual en español en las preguntas del PowerFlex 700 que solo aceptaban la versión en inglés, y se ampliaron los rangos de las dos preguntas de regulación de bus hasta el final de su sección.

**Retrieval** (`scripts/evaluar_retrieval.py` → `artifacts/eval_retrieval.json`; "+fallas" = si la consulta trae código de falla, primero se busca en las secciones de troubleshooting del catálogo):

| Variante | hit@1 | hit@3 | hit@10 | MRR@10 |
|---|---|---|---|---|
| denso (hito 1) | 0.30 | 0.35 | 0.55 | 0.35 |
| BM25 | 0.25 | 0.45 | 0.70 | 0.37 |
| híbrido (RRF) | 0.35 | 0.45 | 0.55 | 0.41 |
| **híbrido + fallas** (default) | **0.60** | **0.80** | **0.95** | **0.72** |
| con la consulta reescrita por el router | 0.50 | 0.80 | 0.90 | 0.65 |
| **router + pregunta original (RRF)** (lo que hace el agente) | 0.50 | 0.80 | **0.95** | 0.66 |

El filtro por metadatos del catálogo es lo que más mueve la aguja (las tablas de códigos de falla quedaban enterradas entre cientos de páginas que mencionan "OverVoltage"); BM25 aporta en códigos y nombres exactos. **Re-ranker: medido, no se activa por defecto.** Se probó un cross-encoder (`BAAI/bge-reranker-v2-m3`, fp16, reordenando 20 candidatos del híbrido + fallas; `scripts/evaluar_retrieval.py --reranker ...` → `artifacts/eval_reranker.json`):

| Variante | hit@1 | hit@3 | hit@10 | MRR@10 | ms por búsqueda |
|---|---|---|---|---|---|
| híbrido + fallas (default) | **0.60** | **0.80** | **0.95** | **0.72** | ~105 |
| híbrido + fallas + re-ranker | 0.40 | 0.50 | 0.90 | 0.51 | ~320 |

Entra en VRAM (embeddings + re-ranker: 2,3 GB de pico medidos; sumado al LLM de 4B se estima ~6,5 GB, no se midió en simultáneo), pero **empeora el orden**: prefiere páginas en el mismo idioma que la pregunta y con texto corrido (por ejemplo, una página general del manual en español) y baja las tablas de códigos en inglés, donde el código es un número en una celda; justo las páginas que responden (E-02, E-07, E-13). BM25 y la prioridad a las secciones de fallas ya resuelven ese caso. Queda disponible como opción (`RERANKER`) para otros corpus.

Las dos últimas filas usan las consultas que escribió el router en una corrida del agente (temperatura 0, `--consultas-router`), así la comparación no depende del ruido del LLM. **La reescritura del router recupera peor que la pregunta del técnico** (MRR 0.65 vs. 0.72): agrega términos en inglés que a veces ayudan (E-11, E-12) y a veces desvían (E-17, E-20). Por eso `buscar_manual` busca con las dos y las fusiona por RRF: recupera el hit@10 (0.95) sin perder los casos donde el router ayuda. Darle más peso a la pregunta original sube el MRR a 0.70, pero con 20 preguntas no se ajustaron pesos (sería sobreajustar al set).

**Agente de punta a punta** (`scripts/evaluar_agente.py` → `artifacts/eval_agente.json`, qwen3.5:4b, juez LLM activado). Corrida 1: base; corrida 2: + lista explícita de citas permitidas en el prompt; corrida 3: + fusión de consultas y corrección de citas corridas; corrida 4 (actual): mismo código, con el set de evaluación revisado.

| Métrica | Corrida 1 | Corrida 2 | Corrida 3 | Corrida 4 (actual) |
|---|---|---|---|---|
| La evidencia recuperada incluye la página esperada | 80 % | 85 % | 90 % | 90 % |
| La respuesta cita la página esperada | 70 % | 65 % | 80 % | 80 % |
| Afirmaciones con cita respaldadas por la fuente | 68 % (167/246) | 67 % (151/225) | 72 % (178/248) | 72 % (152/210) |
| … contando las citas corregidas | — | — | 73 % (+2) | 75 % (+6) |
| Afirmaciones no respaldadas / que citan una página no recuperada | 48 / 22 | 43 / 27 | 47 / 12 | 40 / 4 |
| Respuestas con al menos una cita inválida | 8 / 20 | 5 / 20 | 4 / 20 | 3 / 20 |
| Propuestas que llegan a aprobación / verificaciones descartadas | 20 / 16 | 19 / 13 | 20 / 9 | 19 / 11 |
| Tiempo medio por consulta (router + respuesta + propuesta + juez) | 41 s | 39 s | 41 s | 38 s |

**Variación entre corridas:** con la misma configuración salvo la fusión, otra corrida dio 80 % de afirmaciones respaldadas; la tasa oscila entre ~67 % y ~80 % de una corrida a otra (temperatura 0.2, 20 preguntas). Por eso la fusión se midió en el retrieval con consultas fijas (tabla de arriba) y no con esta tabla. Lectura: el agente encuentra y cita la página correcta en la mayoría de los casos, pero **entre 1 de cada 5 y 1 de cada 3 afirmaciones del modelo 4B no están respaldadas por la página que citan** (mezcla páginas, agrega consejos genéricos, desplaza el número de página). Por eso el chequeo por afirmación se muestra al técnico y la propuesta que va a aprobación solo conserva verificaciones con respaldo.

**Corrección de citas corridas:** si una afirmación no está respaldada por la página que cita pero todos sus términos clave (≥ 2: códigos, parámetros, valores) están en otra fuente recuperada, la cita se reemplaza y se avisa al técnico (`↻ cita corregida`). Es conservadora: corrigió 2 a 4 afirmaciones por corrida (p. ej. un `doc_id` deformado `rok-70-pm001-en` → `rok-750-pm001-en`, p. 317); no cambia el panorama general, pero evita que una cita mal copiada invalide un dato correcto.

**Modelo grande opcional: qwen3.5:9b vs. 4B** (`LLM_MODEL=qwen3.5:9b EMBEDDING_DEVICE=cpu`; dos corridas, la segunda en `artifacts/eval_agente_9b.json`). Con contexto 8192 el 9B ocupa 6,7 GB y entra entero en la GPU, pero no junto con BGE-M3 (~1,5 GB): los embeddings de la consulta van en CPU (son textos cortos). El juez de fidelidad es el mismo modelo que responde, así que la tasa de respaldo de cada fila la mide un juez distinto; las citas inválidas y las verificaciones descartadas no dependen del juez.

| Métrica | 4B (3 corridas) | 9B corrida 1 | 9B corrida 2 |
|---|---|---|---|
| La evidencia recuperada incluye la página esperada | 80–90 % | 85 % | 85 % |
| La respuesta cita la página esperada | 65–80 % | 85 % | 85 % |
| Afirmaciones con cita respaldadas | 67–80 % | 76 % (184/243) | 77 % (192/248) |
| Afirmaciones que citan una página no recuperada | 12–27 | 1 | 0 |
| Respuestas con al menos una cita inválida | 4–8 / 20 | 1 / 20 | 0 / 20 |
| Verificaciones de la propuesta descartadas (sin respaldo) | 9–16 | 1 | 2 |
| Tiempo medio por consulta | 39–41 s | 62 s | 63 s |
| VRAM pico | 5,4 GB (con BGE-M3 en GPU) | 6,7 GB | 6,7 GB |

Lectura: el 9B **casi no inventa citas** (de 12–27 citas a páginas no recuperadas a 0–1) y la propuesta que llega a aprobación pierde muchas menos verificaciones; la tasa de afirmaciones respaldadas queda dentro del rango del 4B (cerca de 1 de cada 4 frases sigue teniendo datos que no están en la página citada). Cuesta ~50 % más de tiempo. El 4B sigue siendo el default porque corre en hardware más modesto.

## Limitaciones

- El agente asiste el diagnóstico; no reemplaza los procedimientos de seguridad ni el criterio del técnico.
- El modelo por defecto (4B) produce afirmaciones no respaldadas (20–33 % según el juez y la corrida): el chequeo de fidelidad las marca y corrige solo las citas corridas; no reescribe el contenido. El 9B elimina casi todas las citas inventadas pero no baja la tasa de afirmaciones sin respaldo (ver Resultados).
- El chequeo léxico solo detecta términos clave inventados (códigos, parámetros, valores); las frases sin esos términos necesitan el juez LLM (`FIDELIDAD_LLM=true`), que suma latencia.
- Qdrant local no admite dos procesos a la vez: no se puede correr el agente mientras corre la evaluación (el agente lo avisa).
- El set de evaluación se revisó contra el texto de los manuales, pero son 20 preguntas sobre 3 equipos: alcanza para comparar variantes, no para estimar el desempeño general.
- Búsqueda web: sin `BRAVE_API_KEY` se usa DuckDuckGo, que limita a los clientes automáticos (en las pruebas respondió con su página anti-bot y sin resultados); cuando pasa, la tool lo avisa y el agente sigue sin web. Con la API de Brave el límite es el del plan contratado. Los resultados son resúmenes del buscador, no el contenido verificado de la página.
- La calidad depende de la cobertura del corpus: hoy faltan, por ejemplo, el manual del VDF WEG CFW900 y el del controlador Lufkin SAM.
