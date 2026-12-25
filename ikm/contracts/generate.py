# -*- coding: utf-8 -*-
"""Generacion de contratos: Pydantic -> JSON Schema -> tipos TypeScript (L0.4).

Una sola definicion (los modelos) produce los tres artefactos. CI verifica que
los tipos TS generados esten actualizados (disenio 20.2 paso 3).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Type

from pydantic import BaseModel

from . import SCHEMA_GENERATION_VERSION, SCHEMA_VERSION
from .utils import atomic_write, write_json_atomic

# --- registro de modelos ------------------------------------------------------

_RELEASE = (
    "Area", "Source", "Concept", "ConceptSections", "VerificationMark", "Relation",
    "RelationType", "TypeBasis", "ExplanationStatus", "Explanation", "JourneyRecord",
    "JourneyKind", "PeriodBasis", "Period", "Publication", "Evidence", "EvidenceKind",
    "EvidenceVariant", "EvidenceReview", "Tour", "TourTargetType", "TourStep",
    "ExplorationState", "ViewType", "Origin", "Camera",
)
_SERVICE = (
    "User", "UserStatus", "Session", "UsageWindow", "WindowKind", "GlobalUsage",
    "Conversation", "Message", "MessageRole", "AbuseEvent", "AbuseKind", "IpWindow",
)


def _import_module() -> Dict[str, Any]:
    from . import release as rel
    from . import service as svc

    mod: Dict[str, Any] = {}
    for n in _RELEASE:
        mod[n] = getattr(rel, n)
    for n in _SERVICE:
        mod[n] = getattr(svc, n)
    return mod


def _is_enum(name: str, mod: Dict[str, Any]) -> bool:
    import enum

    obj = mod.get(name)
    return isinstance(obj, type) and issubclass(obj, enum.Enum)


def _is_model(name: str, mod: Dict[str, Any]) -> bool:
    obj = mod.get(name)
    return isinstance(obj, type) and issubclass(obj, BaseModel)


def _models_by_name() -> Dict[str, Type[BaseModel]]:
    mod = _import_module()
    return {n: mod[n] for n in _RELEASE + _SERVICE if _is_model(n, mod)}


def _named_schema(model: Type[BaseModel], models: Dict[str, Type[BaseModel]]) -> Dict[str, Any]:
    """JSON Schema con definitions locales y $ref por nombre."""
    raw = model.model_json_schema(ref_template="#/$defs/{model}")
    defs = raw.pop("$defs", {})
    text = json.dumps(raw, ensure_ascii=False).replace("#/$defs/", "#/definitions/")
    raw = json.loads(text)
    for name in sorted(defs):
        defs[name] = json.loads(
            json.dumps(defs[name], ensure_ascii=False).replace("#/$defs/", "#/definitions/")
        )
    if defs:
        raw["definitions"] = defs
    return raw


def generate_json_schemas(dest_dir: str) -> List[str]:
    """Escribe schemas/<modelo>.json para cada modelo. Devuelve rutas."""
    from .utils import sha256_text

    models = _models_by_name()
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    written: List[str] = []
    for kind, names in (("release", _RELEASE), ("service", _SERVICE)):
        por_nombre = {n: models[n] for n in names if n in models}
        for n in names:
            if n not in models:
                continue
            schema = _named_schema(models[n], por_nombre)
            schema["title"] = n
            schema["x-entity-kind"] = kind
            path = dest / f"{n}.json"
            write_json_atomic(path, schema)
            written.append(str(path))
    manifest_data = {
        "schema_version": SCHEMA_VERSION,
        "generation_version": SCHEMA_GENERATION_VERSION,
        "hash": sha256_text(
            "\n".join(sha256_text(Path(p).read_text(encoding="utf-8")) for p in written)
        ),
        "archivos": [Path(p).name for p in written],
    }
    write_json_atomic(dest / "_manifest.json", manifest_data)
    return written


# --- TypeScript ---------------------------------------------------------------

_TS_SCALARS = {
    "string": "string",
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
    "object": "Record<string, unknown>",
    "array": "unknown[]",
    "null": "null",
}


def _ident(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", name) or "Anonymous"


def _ts_type(node: Dict[str, Any], mod: Dict[str, Any], models: Dict[str, Type[BaseModel]]) -> str:
    if "$ref" in node:
        name = node["$ref"].rsplit("/", 1)[-1]
        if _is_enum(name, mod):
            return _ident(name)
        if _is_model(name, mod):
            return _ident(name)
        return "unknown"
    if "anyOf" in node:
        branches = [_ts_type(p, mod, models) for p in node["anyOf"]]
        non_null = [t for t in branches if t != "null"]
        base = " | ".join(dict.fromkeys(non_null)) or "unknown"
        if "null" in branches:
            return f"({base}) | null"
        return base
    if node.get("type") == "array":
        return f"Array<{_ts_type(node.get('items', {}), mod, models)}>"
    if node.get("type") == "object":
        props = node.get("properties")
        if props:
            required = set(node.get("required", []))
            fields = ", ".join(
                f"{k}{'?' if k not in required else ''}: {_ts_type(v, mod, models)}"
                for k, v in props.items()
            )
            return "{ " + fields + " }"
        return "Record<string, unknown>"
    if "enum" in node:
        return " | ".join(json.dumps(v, ensure_ascii=False) for v in node["enum"])
    return _TS_SCALARS.get(node.get("type"), "unknown")


def _ts_enum(name: str, mod: Dict[str, Any]) -> str:

    obj = mod[name]
    values = [json.dumps(e.value, ensure_ascii=False) for e in obj]
    return f"export type {name} = " + " | ".join(values) + ";"


def _ts_interface(name: str, schema: Dict[str, Any], mod: Dict[str, Any],
                  models: Dict[str, Type[BaseModel]]) -> str:
    props = schema.get("properties", {})
    required = set(schema.get("required", []))
    lines = [f"export interface {name} {{"]
    for field, spec in props.items():
        optional = "" if field in required else "?"
        lines.append(f"  {field}{optional}: {_ts_type(spec, mod, models)};")
    lines.append("}")
    body = "\n".join(lines)
    # Cada archivo es un modulo: importar los tipos referenciados (DR-L10-04).
    known = [
        n for n in _RELEASE + _SERVICE
        if n != name and (_is_enum(n, mod) or _is_model(n, mod))
    ]
    refs = sorted({n for n in known if re.search(r"\b" + re.escape(n) + r"\b", body)})
    imports = "".join(f"import type {{ {n} }} from './{n}';\n" for n in refs)
    return imports + body


def _write_ts(dest_dir: str, schema_dir: str, mod: Dict[str, Any],
                 models: Dict[str, Type[BaseModel]]) -> List[str]:
    dest = Path(dest_dir)
    (dest / "ts").mkdir(parents=True, exist_ok=True)
    esc: List[str] = []
    header = "// Generado desde contracts. No editar a mano.\n"
    for name in _RELEASE + _SERVICE:
        if not _is_enum(name, mod):
            continue
        path = dest / "ts" / f"{name}.ts"
        atomic_write(path, (header + _ts_enum(name, mod) + "\n").encode("utf-8"))
        esc.append(str(path))
    for name in _RELEASE + _SERVICE:
        if not _is_model(name, mod):
            continue
        schema = json.loads((Path(schema_dir) / f"{name}.json").read_text(encoding="utf-8"))
        path = dest / "ts" / f"{name}.ts"
        atomic_write(path, (header + _ts_interface(name, schema, mod, models) + "\n").encode("utf-8"))
        esc.append(str(path))
    index = "\n".join(
        f"export * from './{n}';"
        for n in _RELEASE + _SERVICE
        if _is_enum(n, mod) or _is_model(n, mod)
    )
    atomic_write(dest / "ts" / "index.ts", (index + "\n").encode("utf-8"))
    return esc


def generate_ts_types(dest_dir: str) -> List[str]:
    """Regenera schemas/ y los tipos TS. Idempotente: mismo input -> mismo output."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    mod = _import_module()
    models = _models_by_name()
    generate_json_schemas(str(dest / "schemas"))
    return _write_ts(dest_dir, str(dest / "schemas"), mod, models)


def regenerate(dest_dir: str) -> Dict[str, Any]:
    from .utils import sha256_text

    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    mod = _import_module()
    models = _models_by_name()
    schemas = generate_json_schemas(str(dest / "schemas"))
    ts = _write_ts(dest_dir, str(dest / "schemas"), mod, models)
    return {
        "schemas": len(schemas),
        "ts": len(ts),
        "hash": sha256_text(
            "\n".join(sha256_text(Path(p).read_text(encoding="utf-8")) for p in schemas + ts)
        ),
    }
