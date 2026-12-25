# -*- coding: utf-8 -*-
"""Regenerates the JSON schemas and TypeScript types from the Pydantic contracts."""
from ikm.contracts.generate import regenerate
r = regenerate("ikm/contracts/generated")
print("regenerado:", r["schemas"], "schemas,", r["ts"], "ts")
