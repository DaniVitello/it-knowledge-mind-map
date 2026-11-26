import re

src = open('main/backend.py', encoding='utf-8').read()
lines = src.splitlines(keepends=True)

# Find top-level class/def boundaries
starts = []
for i, l in enumerate(lines):
    m = re.match(r'^(class |def )(\w+)', l)
    if m:
        starts.append((i, m.group(2)))
starts.append((len(lines), '__END__'))

# Sections that go to notebook.py
notebook_sections = {'ResearchBackend', 'FakeNotebook', 'FakeBackend', '_notebooklm_module', '_map_library_error', 'NotebookLMBackend', 'create_backend'}

# Find imports (lines before first class/def)
first_code = starts[0][0]
imports = lines[:first_code]

backend_lines = []
notebook_lines = []

# notebook.py header
notebook_lines.append('"""Adaptador de NotebookLM (puntos 1.2 y 1.3 del diseno tecnico).\n\n')
notebook_lines.append('Aislado del backend generico. Importa las clases base y utilidades de backend.py.\n"""\n')
notebook_lines.append('from __future__ import annotations\n\n')
notebook_lines.append('from .backend import *\n\n')

for idx, (start_i, name) in enumerate(starts[:-1]):
    end_i = starts[idx+1][0]
    section_lines = lines[start_i:end_i]
    if name in notebook_sections:
        notebook_lines.extend(section_lines)
        notebook_lines.append('\n')
    else:
        backend_lines.extend(section_lines)
        backend_lines.append('\n')

# backend.py = imports + non-notebook sections + re-export from notebook
backend_content = ''.join(imports) + ''.join(backend_lines)
backend_content += '\n# Re-exportar el adaptador de NotebookLM para compatibilidad.\n'
backend_content += 'from .notebook import (  # noqa: E402\n'
backend_content += '    ResearchBackend, FakeNotebook, FakeBackend,\n'
backend_content += '    NotebookLMBackend, _notebooklm_module, _map_library_error,\n'
backend_content += '    create_backend,\n'
backend_content += ')\n'

notebook_content = ''.join(notebook_lines)

open('main/backend.py', 'w', encoding='utf-8').write(backend_content)
open('main/notebook.py', 'w', encoding='utf-8').write(notebook_content)
print('done')
print('backend:', len(backend_content.splitlines()))
print('notebook:', len(notebook_content.splitlines()))
PYEOF