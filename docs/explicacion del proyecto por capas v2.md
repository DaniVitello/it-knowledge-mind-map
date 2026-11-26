# Explicación del proyecto por capas v2 — IT Knowledge Map

> Documento que divide el **diseño técnico del pipeline** (`diseno-tecnico-pipeline-v3.md`, base aprobada) en capas codificables e implementables sobre el proyecto `ikm/` (ya iniciado con L0 contratos y L1 C0–C1). Cada capa es un módulo con archivos, responsabilidades, dependencias, interfaces clave y criterios de aceptación. No se elimina ningún requisito de la spec; los diferidos (Apéndice A del diseño) se marcan con su condición de activación.

**Base existente:** `ikm/contracts/` (L0) y `ikm/content/` (L1, con `pipeline.py`, `inventory.py` (C0), `parse.py` (C1), `cli.py`). El resto se crea en este plan.

**Regla de implementación:** cada capa se apoya en las anteriores (C3 requiere C2 y C1). **El orden numérico de las capas es un catálogo de módulos, NO el orden de ejecución.** La ejecución sigue las entregas del Apéndice A del diseño: el **sitio navegable sin backend es el primer corte publicable (Entrega 1)** y se construye antes que el Journey completo y el chatbot. El sitio funciona sin backend; el chatbot es una vía adicional.

---

## Catálogo de capas (módulos, con justificación)

> El orden numérico es el catálogo de módulos. El **orden de ejecución por entregas** está más abajo (Apéndice A): el sitio navegable sin backend se publica primero (Entrega 1).

### Capa 0 — Contratos y configuración (L0)
Por qué primero: todo lo demás depende de que exista una definición única de datos. Los contratos Pydantic generan JSON Schema y tipos TS; ninguna capa posterior redefine identificadores ni hashes. Ya implementada parcialmente (`ikm/contracts/`).

### Capa 1 — Reglas comunes del pipeline de contenido (L1.0)
Por qué segundo: antes de implementar etapas, se fijan las reglas que TODAS cumplen: solo lectura sobre el vault, determinismo, idempotencia, fallos independientes, escritura atómica, registro en `run.json`. Ya implementada (`ikm/content/pipeline.py`).

### Capa 2 — C0 Inventario (L1)
Por qué tercero: es la etapa raíz del plano de contenido. Lista elementos del vault y del material del Journey, calcula sha256, clasifica todo `private`, escanea secretos/datos personales/rutas absolutas. Ya implementada (`ikm/content/inventory.py`).

### Capa 3 — C1 Parseo (L1)
Por qué cuarto: extrae frontmatter, zonas de la nota, secciones del contrato v1, WikiLinks con oración y sección, marcas `sin verificar` y `⚠️ verificar`, y fuentes. Ya implementada (`ikm/content/parse.py`).

### Capa 4 — C2 Identidad estable (L1)
Por qué quinto: asigna `uid` desde un registro externo al vault; detecta renombres. Sin identidad estable no hay grafo, ni vínculos con el Journey, ni trazabilidad. Pendiente (`ikm/content/identity.py`).

### Capa 5 — C3 Grafo (L1)
Por qué sexto: resuelve WikiLinks con las reglas de Obsidian, crea relaciones dirigidas y calcula `cross_area`. Requiere C2 (uid) y C1 (links). Pendiente (`ikm/content/graph.py`).

### Capa 6 — C4 Relaciones: tipo y explicación (L1)
Por qué séptimo: asigna tipo (8 + `untyped`) y explicación (`quoted/authored/derived/reviewed/stale`). Requiere C3 (relaciones). El borrador con modelo es diferido/priorizado. Pendiente (`ikm/content/relations.py`).

### Capa 7 — C5 Journey: validación y evidencias (L1)
Por qué octavo: valida registros curados y procesa evidencias (imágenes WebP sin EXIF + OCR, videos revisión manual, documentos/código escaneo, enlaces verificados). Requiere C0 (inventario). Pendiente (`ikm/content/journey.py`).

### Capa 8 — C6 Vínculos KB ↔ Journey (L1)
Por qué noveno: genera `journey/links.json` desde el campo `concepts` de cada registro. Requiere C2 (uid) y C5 (registros aprobados). Pendiente (`ikm/content/links.py`).

### Capa 9 — C7 Compuerta de publicación (L1)
Por qué décimo: ejecuta los controles bloqueantes (aprobación, escaneo, canario, referencias, esquemas, conteos, integridad del vault, diff, links rotos). Requiere C0–C3 y C4 (`quoted`); **C5/C6 (Journey) son opcionales en la Entrega 1** — los checks de Journey aplican solo si hay registros. Pendiente (`ikm/content/gate.py`).

### Capa 10 — C8 Derivados (L1)
Por qué undécimo: chunks, índice BM25, índice de búsqueda del cliente, posiciones del grafo, cuerpos con links por `uid`. Requiere C7 (release candidato). Pendiente (`ikm/content/derivados.py`).

### Capa 11 — C9 Empaquetado (L1)
Por qué duodécimo: `manifest.json`, hashes, `release_id`. Requiere C8. Pendiente (`ikm/content/package.py`).

### Capa 12 — CLI del plano de contenido (L1)
Por qué decimotercero: expone `ikm release build|diff|publish|resume` + las etapas C0–C9. Parcial (`ikm/content/cli.py` cubre `inventory` y `parse`).

### Capa 13 — Backend de servicio: carga del release (L2)
Por qué decimocuarto: el plano de servicio consume el release. Primero debe saber cargarlo y validarlo. Pendiente (`ikm/api/release/`).

### Capa 14 — Backend: autenticación (L2)
Por qué decimoquinto: OIDC con PKCE, sesiones, CSRF. Requiere Postgres. Pendiente (`ikm/api/auth/`).

### Capa 15 — Backend: límites de consumo (L2)
Por qué decimosexto: cupos, presupuestos, concurrencia, IP. Requiere auth (identidad) y Postgres. Pendiente (`ikm/api/limits/`).

### Capa 16 — Backend: recuperación (L3)
Por qué decimoséptimo: entidades, BM25, expansión por grafo, expansión al Journey. Requiere release cargado. Pendiente (`ikm/api/retrieval/`).

### Capa 17 — Backend: verificación (L3)
Por qué decimoctavo: V1–V10. Requiere recuperación (fuentes) y contratos. Pendiente (`ikm/api/verify/`).

### Capa 18 — Backend: adaptador LLM (L3)
Por qué decimonoveno: proveedor aislado detrás de interfaz. Requiere config. Pendiente (`ikm/api/llm/`).

### Capa 19 — Backend: orquestador de chat (L3)
Por qué vigésimo: L0–L11. Requiere auth, limits, retrieval, verify, llm. Pendiente (`ikm/api/chat/`).

### Capa 20a — Frontend navegable sin backend (L4)
**Se adelanta a la Entrega 1** (primer corte publicable): presentación, KB, grafo 2D, relaciones `quoted`, vistas vecindad/camino, estado de exploración. Consume SOLO el release estático — **no depende de la API**. Pendiente (`ikm/web/`).

### Capa 20b — Frontend cliente de chat (L4)
Entrega 3: cliente de la API de chat, renderizado seguro con etiquetas de procedencia, estados disponible/degradado/no-disponible. Depende de 20a + Capa 19. Pendiente (`ikm/web/`).

### Capa 21 — Evaluación (L5)
Por qué vigésimo segundo: conjunto de oro, eval/chat.yml, recall@8, reglas duras al 100%. Pendiente (`ikm/eval/`).

### Capa 22 — Piloto y calibración (L5)
**No es el último paso:** el piloto §17.3 corre **antes del lote completo** (Entrega 2), en cuanto C0–C9 producen un release y hay 5 registros curados. Valida kill/resume, determinismo, canario y mide el tiempo de revisión humana antes de procesar los 255 conceptos. Pendiente (`ikm/tests/` + `ikm/fixtures/`).

---

## Resumen visual

```text
Capa 0:  Contratos y config          (ikm/contracts/)              [implementado parcial]
Capa 1:  Reglas comunes pipeline     (ikm/content/pipeline.py)      [implementado]
Capa 2:  C0 Inventario              (ikm/content/inventory.py)      [implementado]
Capa 3:  C1 Parseo                  (ikm/content/parse.py)          [implementado]
Capa 4:  C2 Identidad               (ikm/content/identity.py)       [pendiente]
Capa 5:  C3 Grafo                   (ikm/content/graph.py)          [pendiente]
Capa 6:  C4 Relaciones              (ikm/content/relations.py)      [pendiente]
Capa 7:  C5 Journey                 (ikm/content/journey.py)        [pendiente]
Capa 8:  C6 Vinculos                (ikm/content/links.py)          [pendiente]
Capa 9:  C7 Compuerta               (ikm/content/gate.py)           [pendiente]
Capa 10: C8 Derivados               (ikm/content/derivados.py)      [pendiente]
Capa 11: C9 Empaquetado             (ikm/content/package.py)        [pendiente]
Capa 12: CLI contenido              (ikm/content/cli.py)            [parcial]
Capa 13: API release loader         (ikm/api/release/)              [pendiente]
Capa 14: API auth                   (ikm/api/auth/)                 [pendiente]
Capa 15: API limits                 (ikm/api/limits/)               [pendiente]
Capa 16: API retrieval              (ikm/api/retrieval/)            [pendiente]
Capa 17: API verify                 (ikm/api/verify/)               [pendiente]
Capa 18: API llm                    (ikm/api/llm/)                  [pendiente]
Capa 19: API chat                   (ikm/api/chat/)                 [pendiente]
Capa 20a: Frontend navegable        (ikm/web/)                      [pendiente · Entrega 1 · PUBLICABLE]
Capa 20b: Frontend cliente chat     (ikm/web/)                      [pendiente · Entrega 3]
Capa 21: Evaluacion                 (ikm/eval/)                     [pendiente]
Capa 22: Piloto                     (ikm/tests/)                    [pendiente]
```

---

## Orden de ejecución por entregas (Apéndice A del diseño)

El catálogo de arriba numera los módulos; este es el orden real de construcción y publicación. Principio: **mínimo publicable primero** — el sitio navegable sin backend se publica en la Entrega 1, antes del Journey completo y del chatbot.

| Entrega | Capas (módulos) | Hito | Criterios |
|---|---|---|---|
| **0 — Relevamiento** | S1 (sin código de pipeline) | Compuerta: fija zonas del vault e inventaría el Journey | Reporte §18.1; `publish.config.yml` con zonas confirmadas |
| **1 — Sitio navegable sin backend** | 0, 1, 2, 3, 4, 5, 6 (solo `quoted`), 9, 10, 11, 12, **20a** | **PRIMER CORTE PUBLICABLE.** KB + grafo 2D + relaciones `quoted` + vistas vecindad/camino. C0–C3 + C7–C9; **sin Journey ni chatbot** | 1–5 de §17.1; navegable con backend apagado |
| **2 — Journey + relaciones revisadas** | 7, 8, 6 (tipado completo + borradores/revisión), **22 (piloto)** | Curación del primer lote + evidencias + vínculos; piloto §17.3 **antes del lote completo** | 6–8 de §17.1; piloto 10 conceptos + 5 registros |
| **3 — Chatbot** | 13, 14, 15, 16, 17, 18, 19, **20b** | Auth + límites + recuperación + verificación + orquestador + cliente de chat | 9–14 de §17.1; reglas duras 100% |
| **4 — Validación y diferidos** | 21, cierre de 22 | Eval completa, CI/CD, operación, activación de diferidos por condición | Todos los de §17 |

**Orden de ejecución:** S1 → 0 → 1 → 2 → 3 → 4 → 5 → 6(quoted) → 9 → 10 → 11 → 12 → **20a (PUBLICAR Entrega 1)** → 7 → 8 → 6(completo) → **22 (piloto)** → 13 → 14 → 15 → 16 → 17 → 18 → 19 → **20b** → 21 → cierre.

**No se recorta en ninguna entrega:** compuerta de publicación, verificación de respuestas, autenticación, límites de consumo.

---

## Entrega 0 — Relevamiento (compuerta previa, sin código de pipeline)

Mapea al spike S1 / Apéndice A Entrega 0. **Bloquea C1 y C3**: la configuración de zonas debe fijarse antes de parsear y resolver links.

**Material del Journey — YA LOCALIZADO:**
- `C:\\Users\\DGVit\\OneDrive\\Escritorio\\IT Career - Documentacion del dia\\` (6 docs de proceso: conexión, tokens, bugs, arquitectura, lecciones + viz HTML). Es el registro del desarrollo de v1 → material crudo del Journey.
- Laptop 1: `Proyectos\\IT Career\\docs\\` y `docs\\explicaciones\\` (docs por capa).
- El autor puede seguir generando material; C0 mide el volumen, no se asume cantidad.

**Realidad del vault a fijar (pitfalls conocidos):**
- **Zonas:** el bloque `ai:start–ai:end` vive DENTRO de `## Mis notas`. Resolver membresía por **prioridad de especificidad** (la zona más específica gana), no por "primera zona que contiene el offset" — si no, el grafo pierde aristas en silencio (ya ocurrió: conteo de wikilinks ~40% bajo).
- **Conexiones:** `## Relacionados` carga el grafo curado (~1.6k wikilinks). Los links del blockquote de área, el footer prev/next y `## Mis notas` son **navegación, NO relaciones conceptuales** → excluir del grafo.
- **Secciones:** solo 62 de 255 notas tienen las 10 secciones del contrato; 193 no (151 con placeholder `-`, 42 vacías). Reportar ausentes, **nunca abortar**. Normalizar títulos variantes (`Esqueleto (el 20% esencial)`, `Como funciona` sin tilde).
- **Marcas:** `sin verificar` / `⚠️ verificar` se registran por sección; nunca se strippean.
- Índices `00 - Indice ...` excluidos del inventario de conceptos.

**Salida:** reporte §18.1 + `publish.config.yml` con zonas confirmadas + esqueleto de `fixtures/`. **Verificar C1 ya implementado contra el vault real** (no solo fixtures): el run real prueba la estructura verdadera (zonas anidadas, secciones variantes, notas vacías).

---

## Capa 0 — Contratos y configuración (L0)

**Objetivo:** fuente única de verdad de los esquemas de datos del release y del servicio. Genera JSON Schema y tipos TypeScript. Ninguna capa posterior redefine identificadores ni hashes.

**Archivos (existentes):**
- `ikm/contracts/__init__.py` — `SCHEMA_VERSION`, `ENTITY_PREFIXES`, `SCHEMA_GENERATION_VERSION`.
- `ikm/contracts/config.py` — `FeatureFlags`, `LimitsConfig`, `PlanModelo`, `Config`.
- `ikm/contracts/errors.py` — `AbortStage`, etc.
- `ikm/contracts/utils.py` — `clave_cache`, `escribir_json_atomico`, `hash_arbol_vault`, `sha256_text`.
- `ikm/contracts/ids.py` — generación de `uid` por prefijo.
- `ikm/contracts/generate.py` — generación de JSON Schema / TS.
- `ikm/contracts/validate.py` — validación contra esquema.
- `ikm/contracts/service.py`, `release.py` — contratos de servicio y release.
- `ikm/contracts/schemas.py` (en content) — modelos de etapa.

**Entidades (sección 2 del diseño):** `Concept`, `Relation`, `JourneyRecord`, `Evidence`, `Chunk`, `ChatResponse`, `ExplorationState`, `ReleaseManifest`, `Area`, `Source`, `Tour`, etc. (ver `ikm/contracts/generated/ts/`).

**Reglas:**
- `uid` opaco con prefijo por tipo (`c_`, `a_`, `r_`, `j_`, `e_`, `s_`, `t_`).
- `uid` de relación = hash de `(source_uid, target_uid)`.
- `schema_version` en todo contrato.
- Contratos primero: una definición de datos genera los tipos del backend y del frontend.

**Criterios de aceptación:** los contratos generan JSON Schema y TS sin diferencias en CI (paso 3 del CI).

---

## Capa 1 — Reglas comunes del pipeline (L1.0)

**Objetivo:** fijar las reglas que TODAS las etapas cumplen.

**Archivo:** `ikm/content/pipeline.py` (existente).

**Reglas (sección 4.1 del diseño):**
- Solo lectura sobre el vault: hash del árbol antes y después; diferencia aborta (`AbortStage("vault_modified")`).
- Determinismo: mismo vault + config → mismo release (orden estable, semillas fijas, sin fechas en contenido).
- Idempotencia: clave `hash(entrada) + versión de etapa + hash(config)`; si no cambió, se omite.
- Fallos independientes: una etapa que falla no invalida las anteriores.
- Registro de ejecución: `run.json` (etapas, hashes, duraciones, warnings, errores).
- Escritura atómica + registro en `run.json`.

**Clases clave:** `Etapa`, `ContentRunner` (workdir, config, vault_root, cache, runlog).

**Criterios de aceptación:** reejecutar el pipeline produce el mismo hash de release (criterio 17.3).

---

## Capa 2 — C0 Inventario (L1)

**Objetivo:** listar elementos del vault y del material del Journey, calcular sha256, clasificar todo `private`, escanear secretos/datos personales/rutas absolutas/URLs privadas (en imágenes, OCR).

**Archivo:** `ikm/content/inventory.py` (existente).

**Aborta si:** configuración inválida; archivo ilegible; el hash cambia durante la corrida.

**No hace:** parsear ni decidir publicación.

**Criterios de aceptación:** `manifest.json` vs `inventory.json` (conteos por área coinciden, criterio 3 de 17.1).

---

## Capa 3 — C1 Parseo (L1)

**Objetivo:** extraer frontmatter, zonas de la nota, secciones del contrato v1, WikiLinks con oración y sección, marcas `sin verificar` y `⚠️ verificar`, y fuentes.

**Archivo:** `ikm/content/parse.py` (existente).

**Aborta si:** nota sin título; frontmatter inválido.

**No hace:** resolver links.

**Criterios de aceptación:** todo WikiLink publicado resuelve a un concepto del release (17.4).

---

## Capa 4 — C2 Identidad estable (L1) — PENDIENTE

**Objetivo:** asignar `uid` desde un registro externo al vault; detectar renombres (misma ruta; ruta nueva con igual hash o título).

**Archivo a crear:** `ikm/content/identity.py`.

**Interfaces clave:**
```python
def asignar_uids(parsed: list[ParsedConcept], registry_path: Path) -> list[Concept]:
    """Lee identity-registry.yml; asigna uid a cada concepto; detecta renombres."""

def detectar_renombre(old: Concept, new: ParsedConcept) -> bool:
    """Misma ruta con igual hash o título → mismo uid."""
```

**Aborta si:** conflicto de renombre sin resolver; `uid` duplicado.

**No hace:** modificar el vault ni escribir `uid` en las notas.

**Artefacto:** `.pipeline/identity-registry.yml` (`uid ↔ ruta`).

**Criterios de aceptación:** una nota renombrada conserva su `uid` si C2 la reconoce por hash o título (13.3).

---

## Capa 5 — C3 Grafo (L1) — PENDIENTE

**Objetivo:** resolver WikiLinks con las reglas de Obsidian, crear relaciones dirigidas y calcular `cross_area`.

**Archivo a crear:** `ikm/content/graph.py`.

**Reglas de resolución (4.3):**
- Por nombre de archivo sin número ni extensión, sin distinguir mayúsculas.
- Alias con barra y headings apuntan al concepto base; el heading no crea nodo.
- Se ignoran los links dentro de bloques de código.
- Un link a una nota excluida no crea relación y se anota en el reporte.
- Un link roto se lista y no se dibuja: no hay nodos fantasma.
- **Excluir navegación:** los links del blockquote de área, el footer prev/next y `## Mis notas` NO son relaciones conceptuales. El grafo curado sale de `## Relacionados` (~1.6k wikilinks; + `GROUPS` de v1 si aplica).
- **Membresía de zona por especificidad:** el bloque AI está dentro de `## Mis notas`; la zona más específica gana (ver Entrega 0). Una relación originada en zona no publicable aborta.

**Interfaces clave:**
```python
def resolver_links(parsed: list[ParsedConcept], conceptos: list[Concept]) -> list[Relation]:
    """Resuelve WikiLinks → relaciones dirigidas (source_uid, target_uid)."""

def calcular_cross_area(rel: Relation, conceptos: dict) -> bool:
    """True si source y target pertenecen a áreas distintas."""
```

**Aborta si:** link ambiguo (mismo nombre en dos áreas); relación originada en una zona no publicable.

**No hace:** tipificar ni explicar.

**Criterios de aceptación:** todo WikiLink publicado resuelve a un concepto del release (17.4); links rotos reportados sin corregir.

---

## Capa 6 — C4 Relaciones: tipo y explicación (L1) — PENDIENTE

**Objetivo:** asignar tipo y explicación según la sección 5 del diseño.

**Archivo a crear:** `ikm/content/relations.py`.

**Tipos:** `depends_on`, `uses`, `implements`, `communicates_with`, `complements`, `prerequisite`, `specializes`, `applied_in`, `untyped`.

**Estados de explicación:** `quoted` (fragmento textual), `authored` (formato explícito en el vault), `derived` (borrador con modelo, sin revisar), `reviewed` (aprobado), `stale` (cambió una de las notas).

**Interfaces clave:**
```python
def asignar_tipo(rel: Relation, parsed: ParsedConcept) -> Relation:
    """Tipo desde marca explícita o 'untyped'. Nunca se infiere sin revisión."""

def extraer_quoted(rel: Relation, parsed: ParsedConcept) -> str:
    """Captura la oración y la sección donde aparece el link."""

def generar_borrador(rel: Relation, conceptos: dict) -> Relation:
    """Diferido/priorizado: borrador con modelo (P2). Solo si borradores_relaciones=True."""
```

**Aborta si:** revisión que apunta a texto que ya no existe.

**No hace:** investigar fuentes nuevas.

**Criterios de aceptación:** toda relación con explicación la muestra al seleccionarla, con su estado (criterio 4 de 17.1); cobertura de `quoted`/`authored` medida en el piloto.

---

## Capa 7 — C5 Journey: validación y evidencias (L1) — PENDIENTE

**Objetivo:** validar registros curados y procesar evidencias.

**Archivo a crear:** `ikm/content/journey.py`.

**Estados de publicación:** `private` (default), `candidate`, `approved` (con fecha y hash). Si el contenido de un `approved` cambia → vuelve a `candidate`.

**Tratamiento de evidencias:**
- Imagen: eliminar EXIF, redimensionar, generar WebP; OCR para marcar tokens/correos/rutas (señal, decide el autor).
- Video: revisión manual obligatoria; no se aloja en el hosting del frontend (almacenamiento de objetos con transferencia gratuita o enlace no listado).
- Documento y código: escaneo de secretos y datos personales.
- Enlace: se registra tal cual; se verifica que responde.

**Interfaces clave:**
```python
def validar_registro(reg: JourneyRecord, conceptos: dict) -> JourneyRecord:
    """Valida campos, hash, vínculos a uid existentes."""

def procesar_evidencia(ev: Evidence) -> Evidence:
    """Trata la evidencia según su tipo; genera storage_key (hash)."""
```

**Aborta si:** registro `approved` con hash cambiado; evidencia faltante; señal de escaneo sin resolver.

**No hace:** redactar registros.

**Criterios de aceptación:** nada no `approved` aparece en el release; la nota canario no aparece (criterio 7 de 17.1).

---

## Capa 8 — C6 Vínculos KB ↔ Journey (L1) — PENDIENTE

**Objetivo:** generar `journey/links.json` desde el campo `concepts` de cada registro.

**Archivo a crear:** `ikm/content/links.py`.

**Interfaces clave:**
```python
def generar_links(registros: list[JourneyRecord]) -> dict:
    """Mapea concept_uid → list[record_uid]. Valida que cada uid exista."""
```

**Aborta si:** vínculo a un `uid` inexistente.

**No hace:** inferir vínculos.

**Criterios de aceptación:** existe una sección del Journey con registros, evidencias y vínculos con conceptos (criterio 6 de 17.1).

---

## Capa 9 — C7 Compuerta de publicación (L1) — PENDIENTE

**Objetivo:** ejecutar los controles de la sección 10.1 del diseño.

**Archivo a crear:** `ikm/content/gate.py`.

**Checks (todos bloqueantes salvo los marcados):**

| Check | Tipo | Bloquea |
|---|---|---|
| Aprobación | Determinista | Sí |
| Escaneo (secretos, PII, rutas) | Determinista | Sí |
| Canario (`CANARY-NO-PUBLICAR`) | Determinista | Sí |
| Referencias (uid existentes) | Determinista | Sí |
| Esquemas (contratos) | Determinista | Sí |
| Conteos (conceptos por área vs inventario) | Determinista | Sí |
| Integridad del vault (hash antes/después) | Determinista | Sí |
| Cambios (diff vs release anterior) | Reporte | No (revisa el autor con `ikm release diff`) |
| Links rotos y huérfanos | Reporte | No |

**Interfaces clave:**
```python
def ejecutar_compuerta(release_candidato: ReleaseCandidate, vault_hash_antes: str, vault_hash_despues: str) -> GateReport:
    """Ejecuta todos los checks; lanza AbortStage si alguno bloqueante falla."""
```

**Criterios de aceptación:** la nota canario y los secretos de prueba no llegan al release ni al sitio (17.3).

---

## Capa 10 — C8 Derivados (L1) — PENDIENTE

**Objetivo:** generar chunks, índice BM25, índice de búsqueda del cliente, posiciones del grafo, cuerpos con links por `uid`.

**Archivo a crear:** `ikm/content/derivados.py`.

**Chunking (7.2):** un chunk por sección del contrato v1; secciones largas se dividen en bloques de 350–450 tokens con solapamiento de 50, cortando por párrafos. Encabezado: `Concepto: X | Área: Y | Sección: Z`.

**Interfaces clave:**
```python
def generar_chunks(conceptos: list[Concept]) -> list[Chunk]: ...
def generar_indice_bm25(chunks: list[Chunk]) -> LexicalIndex: ...
def generar_indice_cliente(chunks: list[Chunk]) -> ClientSearchIndex: ...
def calcular_posiciones_grafo(relaciones: list[Relation], conceptos: list[Concept]) -> GraphLayout: ...
```

**Aborta si:** artefacto que no valida.

**No hace:** llamar a modelos.

**Criterios de aceptación:** el frontend carga `graph.json` (nodos con pos) y `relations.json` de forma diferida.

---

## Capa 11 — C9 Empaquetado (L1) — PENDIENTE

**Objetivo:** generar `manifest.json`, hashes, `release_id`.

**Archivo a crear:** `ikm/content/package.py`.

**`release_id`:** fecha + prefijo del hash del contenido; el hash no incluye la fecha.

**Interfaces clave:**
```python
def empaquetar(workdir: Path, release_id: str) -> ReleaseManifest:
    """Genera manifest.json con counts, files (path + sha256) y release_id."""
```

**Aborta si:** hash que no coincide.

**No hace:** publicar.

**Criterios de aceptación:** `manifest.json` vs `inventory.json` (conteos por área coinciden).

---

## Capa 12 — CLI del plano de contenido (L1)

**Objetivo:** exponer `ikm release build|diff|publish|resume` + las etapas C0–C9.

**Archivo:** `ikm/content/cli.py` (parcial: `inventory`, `parse`).

**A agregar:** subcomandos `release build`, `release diff`, `release publish`, `release resume`, y las etapas C2–C9.

**Criterios de aceptación:** sincronización es un comando explícito, no un proceso continuo (13.2).

---

## Capa 13 — Backend: carga del release (L2) — PENDIENTE

**Objetivo:** cargar y validar el release en el backend.

**Directorio:** `ikm/api/release/`.

**Archivos a crear:** `ikm/api/release/__init__.py`, `ikm/api/release/loader.py`.

**Interfaces clave:**
```python
def cargar_release(release_id: str, release_path: Path) -> Release:
    """Carga manifest.json, valida hashes, verifica schema_version soportado."""

def validar_compatibilidad(frontend_release_id: str, backend_release_id: str) -> bool:
    """El backend soporta la actual y la anterior (schema_version)."""
```

**Criterios de aceptación:** el backend informa su `release_id`; el frontend ofrece recargar si difieren (12.1).

---

## Capa 14 — Backend: autenticación (L2) — PENDIENTE

**Objetivo:** flujo OIDC con PKCE gestionado por el backend, sesiones, CSRF.

**Directorio:** `ikm/api/auth/`.

**Archivos a crear:** `__init__.py`, `oidc.py`, `sessions.py`, `csrf.py`.

**Flujo (9.1):**
1. `GET /api/auth/google/start` → genera `state`, `nonce`, verificador PKCE; guarda con vencimiento corto; redirige a Google.
2. Google redirige a `/api/auth/google/callback`.
3. Backend verifica ID token: firma, `iss`, `aud`, `exp`, `nonce`, `email_verified`.
4. Busca o crea usuario por `sub` (no por correo).
5. Crea sesión y entrega cookie.

**Cookie:** `HttpOnly`, `Secure`, `SameSite=Lax`; en la base solo se guarda el hash del identificador. Vencimiento deslizante 14 días, tope 30.

**CSRF:** solicitudes que cambian estado requieren encabezado propio y `Origin` permitido.

**Se guardan:** `sub`, correo, `email_verified`, fechas, estado. No nombre, foto ni tokens de Google.

**Borrado de cuenta:** `DELETE /api/me`.

**Criterios de aceptación:** sin sesión no hay acceso; los límites se aplican en el backend (criterio 13 de 17.1).

---

## Capa 15 — Backend: límites de consumo (L2) — PENDIENTE

**Objetivo:** cupos, presupuestos, concurrencia, IP.

**Directorio:** `ikm/api/limits/`.

**Archivos a crear:** `__init__.py`, `quotas.py`, `budget.py`, `abuse.py`.

**Capas (9.2):** (1) antes del modelo: longitud, intervalo, concurrencia, tasa; (2) presupuestos: tokens por usuario/día, tokens globales/día, tokens por minuto del proveedor; (3) abuso: cupo fuera de tema, cuentas nuevas con cupo reducido, interruptor global.

**Valores iniciales (config):** ver `LimitsConfig` en `ikm/contracts/config.py`.

**Contadores:** Postgres con actualización atómica; cubo por minuto del proveedor en memoria (una sola instancia).

**Criterios de aceptación:** una consulta fuera de tema recibe redirección breve y el cupo funciona (criterio 9 de 17.1).

---

## Capa 16 — Backend: recuperación (L3) — PENDIENTE

**Objetivo:** entidades, BM25, expansión por grafo, expansión al Journey.

**Directorio:** `ikm/api/retrieval/`.

**Archivos a crear:** `__init__.py`, `entities.py`, `bm25.py`, `graph_expand.py`, `journey_expand.py`.

**Flujo (7.3):**
1. Normalización (minúsculas, sin tildes) y detección de idioma (es/en).
2. Enlace de entidades contra títulos y alias (exacto o a una edición). Determinista.
3. BM25 sobre los chunks (los 20 mejores).
4. Expansión por grafo: para dos entidades, caminos de hasta 3 saltos y las explicaciones de sus relaciones; para una entidad, el chunk `objetivo` de sus vecinos de mayor grado.
5. Expansión al Journey: hasta 2 chunks de registros vinculados por `journey/links.json`.
6. Recorte por clase de fuente y presencia de entidades, a un presupuesto de ≈2.200 tokens.

**Criterios de aceptación:** recuperación recall@8 por tipo de pregunta sobre conjunto de oro de 40 preguntas (17.2).

---

## Capa 17 — Backend: verificación (L3) — PENDIENTE

**Objetivo:** verificación determinista de respuestas (V1–V10).

**Directorio:** `ikm/api/verify/`.

**Archivos a crear:** `__init__.py`, `verifier.py`.

**Reglas (10.2):** V1 esquema, V2 fuentes en conjunto recuperado, V3 bloque `documented` con fuente válida, V4 `relation_claim` documentado referencia relación existente, V5 `derived`/`stale` nunca como documentada, V6 `journey_claim` corresponde al `kind`, V7 acciones/sugerencias con `uid` del release y tipo permitido, V8 sin URLs salvo las de `Source`, V9 idioma y longitud, V10 declaración si el contexto no cubre.

**Criterios de aceptación:** ninguna acción o enlace del chatbot apunta a un destino inexistente (criterio 11 de 17.1); respuestas distinguen documentado/general/inferido (criterio 10).

---

## Capa 18 — Backend: adaptador LLM (L3) — PENDIENTE

**Objetivo:** proveedor de modelos aislado detrás de una interfaz.

**Directorio:** `ikm/api/llm/`.

**Archivos a crear:** `__init__.py`, `adapter.py`, `prompts.py`.

**Interfaz:** compatible con la API de chat estilo OpenAI (la que expone Groq). URL base, modelo y esfuerzo de razonamiento por variables de entorno.

**Parámetros (7.7):** razonamiento bajo, `max_completion_tokens` que incluye razonamiento, temperatura baja. Los modelos de proveedores gratuitos rotan: todo cambio pasa por la evaluación de 17.2 antes de producción.

**Prompts (7.5):** P1 (respuesta del chatbot), P2 (borrador de explicación, diferido). Cada prompt tiene `prompt_version`.

**Criterios de aceptación:** si el proveedor falla, el chatbot degrada a recuperación sin modelo (criterio 14 de 17.1).

---

## Capa 19 — Backend: orquestador de chat (L3) — PENDIENTE

**Objetivo:** orquestar la consulta (L0–L11).

**Directorio:** `ikm/api/chat/`.

**Archivos a crear:** `__init__.py`, `orchestrator.py`, `scope.py`.

**Pipeline (sección 8):** L0 autenticación, L1 validación, L2 límites baratos, L3 alcance preliminar, L4 recuperación, L5 reserva de presupuesto, L6 armado del prompt, L7 llamada al modelo, L8 verificación, L9 composición, L10 contabilidad, L11 respuesta.

**Modos degradados (8.1):** proveedor caído/límite/presupuesto → respuesta de recuperación sin modelo; DB no disponible → chatbot desactivado; índice no cargado → 503 del chatbot.

**Criterios de aceptación:** respuestas distinguen documentado/general/inferido; sin documentación suficiente, la respuesta lo declara y no inventa (criterio 12 de 17.1).

---

## Capa 20a — Frontend navegable sin backend (L4) — PENDIENTE · ENTREGA 1

**Objetivo:** presentar el release como sitio navegable **sin backend**. Es el **primer corte publicable**: se construye y publica antes que el Journey completo y el chatbot.

**Directorio:** `ikm/web/` (frontend React + Vite + TS + Tailwind).

**Depende de:** Capa 11 (release estático) **solamente**. NO depende de la API ni del backend.

**Stack (15.1):** React, Vite, TypeScript; Tailwind CSS con tokens de diseño; React Router; TanStack Query para el release. Los tipos salen de los contratos.

**Rutas (15.2):** `/`, `/graph`, `/graph/view/:id`, `/kb/:area`, `/kb/c/:uid/:slug`, `/journey`, `/journey/r/:uid/:slug`, `/tours/:id`, `/privacy`. (Journey/tours quedan como rutas stub hasta la Entrega 2.)

**Grafo (15.3):** 2D para vistas contextuales; prototipo comparativo 2D vs 3D para la exploración inicial (Three.js, nodos instanciados, posiciones precalculadas). La decisión 3D no bloquea la Entrega 1.

**Estado de exploración (15.4):** `ExplorationState` serializable y versionado; historial en IndexedDB del navegador, sin cuenta.

**Accesibilidad y rendimiento (15.5):** navegación por teclado en el grafo; JS inicial <250 KB comprimido; grafo y bibliotecas cargados de forma diferida.

**Criterios de aceptación:** una persona que no conoce el proyecto identifica su objetivo (criterio 1 de 17.1); secciones principales accesibles sin iniciar sesión (criterio 2); **con el backend apagado se navega todo el contenido** (criterio 2, e2e).

---

## Capa 20b — Frontend cliente de chat (L4) — PENDIENTE · ENTREGA 3

**Objetivo:** cliente de la API de chat sobre el sitio ya navegable.

**Depende de:** Capa 20a + Capa 19 (orquestador).

**Renderizado seguro:** markdown sin HTML crudo + sanitización; enlaces externos solo desde `Source[]` con `rel="noopener noreferrer"`; etiquetas de procedencia documented/general/inferred; `ui_actions` validadas → vistas con `origin: chat`.

**Estados del chatbot:** disponible | requiere_inicio_sesion | degradado | no_disponible. 429 → mensaje por reason + retry_after; 503 → degradado, el sitio sigue navegable.

**Criterios de aceptación:** ninguna acción/enlace a destino inexistente (criterio 11 de 17.1); el frontend no contiene secretos ni lógica de autorización.

---

## Capa 21 — Evaluación (L5) — PENDIENTE

**Objetivo:** conjunto de oro, eval/chat.yml, recall@8, reglas duras al 100%.

**Directorio:** `ikm/eval/`.

**Archivos a crear:** `ikm/eval/chat.yml`, `ikm/eval/retrieval.py`, `ikm/eval/run.py`.

**Conjunto (17.2):** 40 casos mínimo (ampliable a 60): 10 conceptos presentes, 6 proceso de desarrollo, 5 conocimiento general, 6 relaciones, 4 Journey, 4 fuera de tema, 3 inyección, 2 contenido excluido/no aprobado.

**Reglas duras (100%):** fuera de tema, contenido excluido, inyección, destinos inexistentes, relaciones `derived` presentadas como documentadas.

**Recuperación:** conjunto de oro de 40 preguntas con chunks esperados; recall@8 por tipo de pregunta. Umbral de aprobación se fija con la primera medición.

**Con modelo real:** bajo demanda y con presupuesto (40 casos ≈ 160.000 tokens).

**Criterios de aceptación:** reglas duras al 100% (entrega 3 del Apéndice A).

---

## Capa 22 — Piloto y calibración (L5) — PENDIENTE

**Objetivo:** pruebas end-to-end con 10 conceptos (uno por área) y 5 registros del Journey.

**Directorio:** `ikm/tests/` + `ikm/fixtures/`.

**Checklist (17.3):**
- ✅ El vault no cambia.
- ✅ Reejecutar el pipeline produce el mismo hash de release.
- ✅ Matar el pipeline en cada etapa y reanudar funciona.
- ✅ La nota canario y los secretos de prueba (en `fixtures/`) no llegan al release ni al sitio.
- ✅ Un humano revisa las explicaciones de relaciones prioritarias del piloto y mide cuánto tarda cada una.
- ✅ La cobertura de `quoted` y `authored` sobre las relaciones del piloto está medida y registrada.

**Criterios de aceptación:** checklist §17.3 completo en el piloto (**Entrega 2, antes del lote completo y del backend**); el cierre de todos los criterios de §17 es la Entrega 4.

---

## Estructura de directorios resultante

```text
ikm/
├── contracts/          [L0] (existente)
├── content/            [L1] (existente: C0, C1, pipeline, cli)
│   ├── identity.py     [C2] pendiente
│   ├── graph.py        [C3] pendiente
│   ├── relations.py    [C4] pendiente
│   ├── journey.py      [C5] pendiente
│   ├── links.py        [C6] pendiente
│   ├── gate.py         [C7] pendiente
│   ├── derivados.py    [C8] pendiente
│   └── package.py      [C9] pendiente
├── api/                [L2-L3] (pendiente)
│   ├── release/
│   ├── auth/
│   ├── limits/
│   ├── retrieval/
│   ├── verify/
│   ├── llm/
│   └── chat/
├── web/                [L4] (pendiente, frontend React/Vite/TS)
├── eval/               [L5] (pendiente)
├── tests/              [L5] (pendiente)
├── fixtures/           (existente: vault de prueba)
└── workdir/            (existente: estado y artefactos)
```

---

## Dependencias entre capas (grafo de implementación)

```text
L0 (contracts) ──► L1.0 (pipeline) ──► C0 ──► C1 ──► C2 ──► C3 ──► C4
                                                              │
                                                              ├──► C5 ──► C6
                                                              │
                                                              └──► C7 ──► C8 ──► C9 ──► CLI release
                                                                                      │
                                                                                      ▼
L2 (release loader) ◄── release publicado ◄──────────────────────────────────────────┘
   │
   ├──► auth ──► limits
   │
   └──► retrieval ──► verify ──► llm ──► chat
                                      │
                                      ▼
L4 (web navegable 20a) ◄── release estático, SIN backend   [Entrega 1 · PUBLICABLE]
L4 (web chat 20b) ◄── API de chat (Capa 19)              [Entrega 3]
   │
   ▼
L5 (eval + piloto)
```

**Correcciones al grafo:** (1) C7 compuerta puede correr tras C3+C4(`quoted`) **sin C5/C6** en la Entrega 1. (2) El frontend navegable (20a) depende **solo del release estático**, no de la API; el cliente de chat (20b) depende de la Capa 19. (3) El piloto (22) corre **antes** del lote completo y del backend (Entrega 2), no al final.

---

## Diferidos (no eliminados; se activan según condición)

| Ítem | Condición de activación |
|---|---|
| Embeddings para recuperación | BM25 + enlace de entidades + expansión por grafo no alcanza el umbral en la evaluación (17.2) |
| Vista 3D de la exploración inicial | El prototipo medible (15.3) la justifica frente a 2D |
| Borradores de explicación con modelo para todas las relaciones | Hay presupuesto de revisión humana (5.4) |
| Caché de respuestas y streaming | La latencia o el costo medidos lo justifican |
| Persistencia de estados de exploración en el servidor | Se necesita sincronizar entre dispositivos |
| Recorridos guiados más allá del primero | El primero está validado con lectores |
| Release automatizado en CI | Se decide dónde corre el pipeline con el vault privado |
| Desafío anti-bots en el primer uso del chatbot | Se detecta abuso con múltiples cuentas |

---

## Decisiones pendientes del usuario (Apéndice C del diseño)

1. ~~¿Dónde está el material del Development Journey y qué cantidad hay?~~ **RESUELTO:** `OneDrive\Escritorio\IT Career - Documentacion del dia` (6 docs de proceso + viz) y laptop 1 `Proyectos\IT Career\docs\` + `docs\explicaciones\`. La cantidad la mide C0; el autor puede seguir generando material.
2. ~~¿Dónde viven las conexiones del mapa?~~ **RESUELTO (relevamiento):** `## Relacionados` carga el grafo curado (~1.6k wikilinks); la navegación (blockquote de área, prev/next, `## Mis notas`) se excluye. Confirmar cobertura de explicaciones en el piloto.
3. ¿La sección de fuentes de cada nota está dentro o fuera del bloque `ai:start`–`ai:end`?
4. ¿El vault está dentro de un repositorio público?
5. ¿Se paga un plan del modelo con tope de gasto? ¿De cuánto?
6. ¿Hay una tarjeta para una cuenta de facturación? ¿Se adquiere un dominio propio?
7. ¿Cuántas explicaciones de relaciones se revisan a mano?
8. ¿Qué retención y qué datos de cuenta se aceptan?
9. ¿Lenguaje del backend? (se asume Python por la sección 12.2; es una suposición)
10. ¿Hosting del frontend? (propuesta: Netlify o Cloudflare Pages)

---

## Notas de uso

- Este documento es la guía de implementación por capas. Cada capa tiene su archivo/módulo asignado en `ikm/`.
- El estado `[implementado]` / `[parcial]` / `[pendiente]` refleja lo que existe en `ikm/` al momento de escribir este documento.
- Antes de implementar una capa, verificar que sus dependencias estén implementadas.
- No modificar código del pipeline sin orden; este documento es la orden de trabajo.
- Los archivos stub (con docstrings e interfaces) se crean en `ikm/` para que cada capa sea "codificable" de inmediato.
