# -*- coding: utf-8 -*-
"""Topic scope classification (L3, layer 19)."""
from __future__ import annotations

import re
from typing import Any, Literal

# Software engineering terms for deterministic classification
SE_TERMS = {
    "software", "codigo", "programacion", "algoritmo", "estructura de datos",
    "patron", "arquitectura", "api", "http", "tcp", "udp", "dns", "ip",
    "base de datos", "sql", "nosql", "frontend", "backend", "react", "vue",
    "angular", "node", "python", "javascript", "typescript", "java", "go",
    "rust", "docker", "kubernetes", "linux", "git", "ci", "cd", "testing",
    "deploy", "infraestructura", "red", "protocolo", "seguridad", "auth",
    "oauth", "jwt", "rest", "graphql", "microservicio", "monolito",
    "cache", "redis", "postgres", "mongo", "orm", "mvc", "solid", "dry",
    "kiss", "clean code", "refactoring", "debug", "profiling",
}

# Vocabulary of the other map areas (UX/UI, Product, Project, AI, data, OS, networking)
OTHER_TERMS = {
    "ux", "ui", "experiencia de usuario", "interfaz", "diseno", "design",
    "usabilidad", "accesibilidad", "jerarquia", "visual", "prototipo", "wireframe",
    "producto", "product", "roadmap", "backlog", "sprint", "scrum", "agile",
    "kanban", "stakeholder", "mvp", "product market fit", "go to market",
    "pricing", "estimacion", "estimation", "planificacion", "planning",
    "riesgo", "risk", "presupuesto", "cronograma", "wbs",
    "ai", "inteligencia artificial", "machine learning", "ml", "embeddings",
    "llm", "red neuronal", "deep learning", "rag", "prompt", "token",
    "fine tuning", "transformer", "atencion", "attention", "computer vision",
    "nlp", "analytics", "data", "dato", "sistema operativo", "operating system",
    "networking", "internet", "proceso", "process", "ingenieria",
}
SE_TERMS = SE_TERMS | OTHER_TERMS

SMALLTALK_TERMS = {
    "hola", "hello", "hi", "buenos dias", "buenas", "gracias", "thanks",
    "adios", "chau", "bye", "como estas", "que tal",
}


def _contains_term(normalized_text: str, term_text: str) -> bool:
    """True if `term_text` appears in the text as a whole word or phrase.

    Word boundaries: "go" does not match inside "gano". Terms with several
    words accept any whitespace between them.
    """
    pattern = r"\b" + r"\s+".join(re.escape(p) for p in term_text.split()) + r"\b"
    return re.search(pattern, normalized_text) is not None


def _normalize(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().strip()


def classify_scope(question: str, retrieval: Any) -> Literal[
        "in_project", "in_general_se", "meta", "smalltalk", "out"]:
    """Deterministic first; in the ambiguous zone the model declares scope_verdict.

    Rules:
    - smalltalk: greetings and courtesies.
    - out: no matches and no technical terms.
    - in_project: contains project terms or linked entities.
    - in_general_se: software engineering without a specific note.
    - meta: about the platform or the tours.
    """
    normalized_question = _normalize(question)

    # Smalltalk
    for term in SMALLTALK_TERMS:
        if _contains_term(normalized_question, term):
            # Only if the question is short (a greeting)
            if len(normalized_question.split()) <= 4:
                return "smalltalk"

    # Meta
    meta_terms = {"plataforma", "recorrido", "tour", "como funciona el sitio", "que es it knowledge map"}
    for term in meta_terms:
        if _contains_term(normalized_question, term):
            return "meta"

    # Look for software engineering terms
    has_se_term = False
    for term in SE_TERMS:
        if _contains_term(normalized_question, term):
            has_se_term = True
            break

    # Linked project entities (list of uids) -> in_project
    if isinstance(retrieval, (list, tuple)) and len(retrieval) > 0:
        return "in_project"
    if retrieval is not None:
        entities = getattr(retrieval, "entities", None) or []
        if entities:
            return "in_project"

    if has_se_term:
        # If the question mentions a specific project concept
        # (detected through entity linking), it is in_project
        return "in_general_se"

    # No technical or software engineering terms -> out
    return "out"
