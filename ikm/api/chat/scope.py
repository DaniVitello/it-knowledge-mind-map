# -*- coding: utf-8 -*-
"""Clasificacion de alcance tematico (L3, capa 19)."""
from __future__ import annotations

import re
from typing import Any, Literal

# Terminos de ingenieria de software para clasificacion determinista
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

# Vocabulario de las demas areas del mapa (UX/UI, Product, Project, AI, datos, SO, redes)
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
    """True si `termino` aparece como palabra/frase completa en el texto.

    Boundaries de palabra: "go" no matchea dentro de "gano". Los terminos
    de varias palabras aceptan cualquier whitespace entre palabras.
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
    """Primero determinista; en zona ambigua el modelo declara scope_verdict.

    Reglas:
    - smalltalk: saludos y cortesias.
    - out: sin coincidencias ni terminos tecnicos.
    - in_project: contiene terminos del proyecto o entidades enlazadas.
    - in_general_se: ingenieria de software sin nota especifica.
    - meta: sobre la plataforma o los recorridos.
    """
    normalized_question = _normalize(question)

    # Smalltalk
    for term in SMALLTALK_TERMS:
        if _contains_term(normalized_question, term):
            # Solo si la pregunta es corta (saludo)
            if len(normalized_question.split()) <= 4:
                return "smalltalk"

    # Meta
    meta_terms = {"plataforma", "recorrido", "tour", "como funciona el sitio", "que es it knowledge map"}
    for term in meta_terms:
        if _contains_term(normalized_question, term):
            return "meta"

    # Buscar terminos SE
    has_se_term = False
    for term in SE_TERMS:
        if _contains_term(normalized_question, term):
            has_se_term = True
            break

    # Entidades del proyecto enlazadas (lista de uids) -> in_project
    if isinstance(retrieval, (list, tuple)) and len(retrieval) > 0:
        return "in_project"
    if retrieval is not None:
        entities = getattr(retrieval, "entities", None) or []
        if entities:
            return "in_project"

    if has_se_term:
        # Si la pregunta menciona un concepto especifico del proyecto
        # (se detectaria por enlace de entidades), es in_project
        return "in_general_se"

    # Sin terminos tecnicos ni SE -> out
    return "out"
