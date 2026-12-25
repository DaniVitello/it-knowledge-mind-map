"""Centralized prompts of the it-concept-map pipeline."""
from __future__ import annotations

from typing import Any

CONTRACT_SECTIONS = [
    "Objetivo",
    "Ideas clave",
    "Cómo funciona",
    "Detalles",
    "Ejemplo mínimo",
    "Errores comunes",
    "Estado actual",
    "Conexiones",
    "Ruta de estudio",
    "Preguntas de repaso",
]


def build_prompt(concept: Any, raw: dict, sources: dict,
                 area_context: dict | None = None, feedback: list[str] | None = None) -> str:
    import areas as areas_mod
    if area_context is None:
        area_context = areas_mod.resolve_for_concept(concept.id, concept.area,
                                                     frontmatter=concept.frontmatter)
    ctx = area_context or {}
    roles = ctx.get("professional_roles") or [f"experto en {concept.area}"]
    roles_str = " y ".join(roles)
    main_role = roles[0]
    framing = ctx.get("context_framing") or ""
    questions = ctx.get("context_questions") or []
    style_example = ctx.get("style_example") or ""
    response_mode = ctx.get("response_mode") or ""
    mode_text = {
        "lista": "en formato de listas ordenadas, con prosa breve entre ellas",
        "libre": "en prosa libre, con ejemplos concretos",
    }.get(response_mode, "en prosa clara, con ejemplos concretos")
    questions_text = ""
    for q in questions:
        questions_text += f"- {q}\n"
    if not questions_text:
        questions_text = "(no definidas)\n"

    title = concept.title
    area = concept.area
    key_ideas = ", ".join(concept.key_ideas) if concept.key_ideas else "(no definidas)"
    connections = ", ".join(concept.connections) if concept.connections else "(ninguno)"
    volatility = getattr(concept, "volatility", "semi_stable")
    if hasattr(volatility, "value"):
        volatility = volatility.value

    sources_list = ""
    for s in sources.get("sources", []):
        sources_list += f"- {s.get('source_id')}: {s.get('title', '')} ({s.get('url', '')})\n"

    answers_text = ""
    for a in raw.get("answers", []):
        answers_text += f"\n### Grupo {a.get('group', '')} ({a.get('qid', '')})\n{a.get('answer_md', '')}\n"

    context_block = f"""CONTEXTO PROFESIONAL (area: {area})
- Rol: Sos {roles_str} y un excelente docente.
- Contexto profesional: {framing}
- Estilo de ejemplo esperado: {style_example}
- Modo de respuesta: respondé {mode_text}
- Preguntas de contexto que la nota debe responder:
{questions_text}
"""

    prompt = f"""Estas ayudando a una persona autodidacta a construir un mapa conceptual interconectado de ingenieria de software.

{context_block}
CONCEPTO: {title}
AREA: {area}
IDEAS PRINCIPALES (definidas por el autor): {key_ideas}
CONCEPTOS CONECTADOS: {connections}
ESTABILIDAD: {volatility}

REGLAS INNEGOCIABLES
1. Usa SOLO las fuentes del notebook. Si las fuentes no permiten afirmar algo, NO lo incluyas en el texto. No escribas "sin verificar" ni "??" en el texto visible.
1b. PROHIBIDO escribir "(sin verificar)", "??", "sin verificar" o cualquier marcador de incertidumbre en el texto. Si no tienes fuente, omiti la afirmacion. Este marcador es metadata interna y NUNCA aparece en el output.
2. No inventes URLs, versiones, fechas, estadisticas, estandares, funcionalidades ni relaciones.
3. Contexto antes que definicion: explica que significa y para que sirve DENTRO del area {area}.
4. Principio 20/80: primero las 3 a 5 ideas que dan el modelo mental.
5. Nada de historia innecesaria, listas interminables, definiciones circulares ni copiar documentacion.
6. Menciona conceptos conectados por nombre (sin usar [[...]]). Explica la naturaleza de la relacion.
7. Espanol claro y directo; terminos tecnicos en ingles cuando son el estandar.
8. Respondé SOLO con las secciones pedidas, cada una con su encabezado de nivel 2 EXACTO (## Nombre). Sin introduccion ni cierre.
9. Usa acentos correctos en español (á, é, í, ó, ú, ñ, ü). No generes caracteres corruptos.
10. Máximo 6000 caracteres en total para todas las secciones combinadas.
11. Cita la fuente (URL) cuando afirmes algo verificable, especialmente en "Estado actual" y datos concretos. No inventes URLs.
12. En "Estado actual", solo menciona tecnologias, frameworks o herramientas que aparezcan en las fuentes. No inventes nombres.
13. Nombra el area "{area}" tal cual al menos una vez en el texto.
14. En "Estado actual" usa explicitamente las palabras "estable" (fundamentos) y "actual" (practica moderna).

FUENTES DISPONIBLES:
{sources_list}

RESULTADOS DE INVESTIGACION:
{answers_text}

TAREA: escribi unicamente estas secciones, con estos encabezados exactos y en este orden:
{chr(10).join('## ' + s for s in CONTRACT_SECTIONS)}

GUIA POR SECCION
- Objetivo: Redacta un parrafo corrido (no bullets, no preguntas) que responda en prosa natural: para que lo uso, que problema resuelve, donde aparece en el trabajo de un {main_role}, que puedo hacer despues de entenderlo, cuando no necesito preocuparme. Primera persona ("Utilizo...", "Resuelvo..."). Maximo 200 palabras. La definicion formal va despues.
- Ideas clave: entre 3 y 5 ideas fundamentales, como lista numerada, cada una con una o dos frases. Las IDEAS PRINCIPALES del autor (listadas en el contexto) son la base: las ideas clave deben cubrir al menos esas ideas, aunque puede expandirlas o reorganizarlas.
- Cómo funciona: que ocurre cuando se usa, paso a paso, conectado a las ideas clave.
- Detalles: progresion de lo basico a lo intermedio y lo avanzado, colgando de las ideas clave.
- Ejemplo mínimo: el ejemplo mas chico que muestre el concepto funcionando. Siempre incluir un bloque de codigo. Si no hay ejemplo respaldado por las fuentes, escribilo igual de simple.
- Errores comunes: los errores y malentendidos reales, con una linea sobre como evitarlos.
- Estado actual: separa fundamentos estables de practica moderna. Cada afirmacion sensible al tiempo debe salir de una fuente. Si no puedes respaldar una afirmacion, omitila por completo. NUNCA escribas "(sin verificar)" ni "??" ni parentesis similares en el texto. Es metadata interna, no contenido visible.
- Conexiones: exactamente 3 conceptos conectados por nombre (sin [[...]]), priorizando conceptos de OTRAS areas (al menos uno de otra area). Para cada uno, indica si es prerequisito, dependiente o complementario, y una frase que explique la naturaleza de la relacion.
- Ruta de estudio: que conviene saber antes (prerrequisitos) y como avanzar despues, de fundamentos a avanzado. Debe ser especifico del tema, no generico.
- Preguntas de repaso: exactamente 5 preguntas, mezclando comprension y aplicacion. Cada pregunta termina con "?".
"""
    if feedback:
        prompt += ("\nCORRECCIONES OBLIGATORIAS: la version anterior fue rechazada por estos motivos. "
                   "Corregilos todos sin perder lo demas:\n" + "\n".join(f"- {f}" for f in feedback) + "\n")
    return prompt
