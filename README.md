# Agente de troubleshooting de mantenimiento

Trabajo final — **AI Agent Developer (ITBA)**.

Agente que asiste en el diagnóstico de fallas de equipos industriales de oil & gas (variadores de frecuencia, controladores de pozo, motocompresores, top drive, BOP, instrumentación) a partir de manuales de fabricantes, instructivos internos e historial de fallas resueltas. Corre **100 % local** con modelos open source.

```
Técnico: "El variador de un pozo con AIB paró por falla de sobretensión en el bus DC"
Agente:  causas probables → verificaciones → acciones,
         con citas [doc_id, pág.] al manual y a casos previos similares
```

## Cómo funciona

1. **Catálogo** (`data/catalog/catalogo_documentos.json`): define qué documentos se indexan y con qué tags (clase de equipo, conjunto, fabricante, modelo, tipo de contenido, rangos de páginas por sección).
2. **Ingesta**: extracción de texto por página (OCR para escaneados), chunking por sección y herencia de metadatos documento → sección → chunk.
3. **Retrieval híbrido**: embeddings multilingües (BGE-M3) + BM25, fusión RRF y filtros por metadatos (clase, modelo y, si hay código de falla, prioridad a las secciones de troubleshooting). Medido con un set de preguntas con doc + página esperados.
4. **Agente (LangGraph)**: identifica el equipo y **decide** qué hacer en cada paso (buscar en el manual, buscar casos similares en el historial, pedir un dato al técnico o responder). Responde en español citando fuentes y chequea **por afirmación** que la página citada respalde lo que dice.
5. **Aprobación humana (HITL)**: arma una **propuesta de intervención** (seguridad, verificaciones con cita, intervención, escalamiento) y se detiene hasta que un responsable la **aprueba, modifica o rechaza**. Si se aprueba, emite una **orden de trabajo simulada**. El estado de cada diagnóstico persiste en SQLite: se puede dejar pendiente y retomar después.

```
identificar_equipo → decidir ─┬─ buscar_manual / buscar_historial ─→ decidir
        ▲                     ├─ pedir_datos (pausa: dato del técnico)
        └─────────────────────┤
                              └─ responder → proponer_intervencion → aprobacion (pausa: responsable)
                                                    ▲                    ├─ modificar ─┘
                                                    │                    ├─ rechazar → fin
                                                    │                    └─ aprobar  → orden de trabajo simulada
```

## Stack

Python 3.12 · uv · Ollama (Qwen 3.5) · LangGraph · sentence-transformers (BGE-M3) · Qdrant · PyMuPDF · OCRmyPDF/Tesseract · pytest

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
| `USE_REAL_LLM` | `false` | `false` = provider simulado (sin Ollama). |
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

## Uso

```bash
uv run python -m troubleshooting_agent.catalog list         # qué documentos entran según CORPUS
uv run python -m troubleshooting_agent.ingest               # manuales → data/chunks/chunks.jsonl; historial → data/chunks/historial.jsonl
uv run python -m troubleshooting_agent.retrieval.index      # embeddings BGE-M3 + índices Qdrant local (manuales + historial)
uv run python -m troubleshooting_agent.agent "el PowerFlex 700 paró por F5 OverVoltage"   # una consulta
uv run python -m troubleshooting_agent.agent --contexto     # modo interactivo, mostrando la evidencia
uv run python -m troubleshooting_agent.agent --pendientes   # diagnósticos pausados (esperando datos o aprobación)
uv run python -m troubleshooting_agent.agent --reanudar <thread_id>   # retomar uno (aunque sea en otra sesión)
uv run python scripts/evaluar_retrieval.py                  # denso vs BM25 vs híbrido → artifacts/eval_retrieval.json
uv run python scripts/evaluar_agente.py                     # agente de punta a punta + fidelidad → artifacts/eval_agente.json
uv run python scripts/ficha_revision.py                     # fichas para revisar a mano el set de eval y el historial → artifacts/revision/
uv run pytest                                               # tests (sin red, GPU ni Ollama)
```

Para usar el LLM real: `USE_REAL_LLM=true` en `.env` y Ollama corriendo con el modelo de `LLM_MODEL`. Si Ollama no responde o falta el modelo, el agente avisa y responde en modo simulado (lista los fragmentos recuperados con su cita). La primera indexación descarga BGE-M3 (~2,3 GB) en la cache de Hugging Face.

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
                fidelidad por afirmación, propuesta + orden de trabajo, estado (SQLite)
    skills/     skill de troubleshooting (procedimiento, seguridad, escalamiento)
tests/
notebooks/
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
- [ ] OCR de escaneados y corpus completo (opcional)

## Resultados (corpus demo, 21/11)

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
- El set de evaluación se revisó contra el texto de los manuales, pero son 20 preguntas sobre 3 equipos: alcanza para comparar variantes, no para estimar el desempeño general. El historial sintético sigue sin revisión de un técnico.
- Búsqueda web: sin `BRAVE_API_KEY` se usa DuckDuckGo, que limita a los clientes automáticos (en las pruebas respondió con su página anti-bot y sin resultados); cuando pasa, la tool lo avisa y el agente sigue sin web. Con la API de Brave el límite es el del plan contratado. Los resultados son resúmenes del buscador, no el contenido verificado de la página.
- La calidad depende de la cobertura del corpus: hoy faltan, por ejemplo, el manual del VDF WEG CFW900 y el del controlador Lufkin SAM.
