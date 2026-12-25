# -*- coding: utf-8 -*-
"""Contracts of IT Knowledge Map v2 (layer L0).

Single source of truth for the data schemas of the release and the service.
The Pydantic schemas generate JSON Schema and the TypeScript types (L0.4);
no later layer redefines identifiers or hashes.
"""

__all__ = [
    "SCHEMA_VERSION",
    "ENTITY_PREFIXES",
    "SCHEMA_GENERATION_VERSION",
]

SCHEMA_VERSION = "2.0.0"
ENTITY_PREFIXES = {
    "concept": "c_",
    "area": "a_",
    "relation": "r_",
    "journey": "j_",
    "evidence": "e_",
    "source": "s_",
    "tour": "t_",
}
SCHEMA_GENERATION_VERSION = 1
