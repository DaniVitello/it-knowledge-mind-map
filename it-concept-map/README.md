# Pipeline de conceptos IT (v1)

Completa las notas de un vault de Obsidian: busca fuentes en la web, redacta,
valida y escribe dentro del bloque `<!-- ai:start -->` de cada nota. Lo que
escribas fuera del bloque no se toca nunca.

## Uso

```bash
cp config.example.yaml config.yaml   # completar claves y credenciales
py cli.py check                      # que falta para poder correr (no gasta cuota)
py cli.py plan                       # que haria, por fase (no ejecuta nada)
py cli.py pilot --limit 3 --dry-run  # prueba real sin escribir en el vault
py cli.py run --area "Backend"       # completa lo pendiente
```

Si una corrida se corta o queda en pausa, repetir el mismo comando: retoma en la
fase que faltaba, sin volver a gastar lo ya hecho.

| Necesito... | Comando |
|---|---|
| Completar un concepto | `py cli.py run --concept "VLAN"` |
| Reintentar lo que fallo | `py cli.py retry` |
| Agregar un concepto que falta | `py cli.py add "VLAN" --area "Networking / Internet" --idea "Segmentacion"` |
| Conservar mi edicion a mano | `py cli.py approve "VLAN"` |
| Descartarla y regenerar | `py cli.py run --concept "VLAN" --force` |
| Rehacerla si no la edite a mano | `py cli.py run --concept "VLAN" --redo` |
| Rehacer lo que ya vencio | `py cli.py run --stale` |
| Ver el estado | `py cli.py status` |

Codigos de salida de `run` y `retry`: `0` bien, `1` hubo fallos, `2` en pausa
(cuota, credenciales o red; se retoma repitiendo el comando), `3` hay notas
editadas a mano que esperan aprobacion.

## Como decide que hacer

```
research -> synthesis -> validation -> writing -> closing
                ^             |
                +-- corrige --+   (una vez, con los motivos del rechazo)
```

- **El estado guardado manda.** Cada fase lee lo que dejo la anterior en
  `workdir/concepts/<id>/`; la siguiente se deduce de ahi.
- **Sin fuentes no hay nota.** Se buscan en la web, primero en los dominios del
  area; si no aparece ninguna, el concepto falla en vez de inventar.
- **Un servicio caido pausa el lote**, no marca conceptos como fallidos.
- **Lo escrito a mano no se pisa.** La nota queda en `needs_review` hasta aprobarla;
  aprobada, solo la reemplaza `--force`. Si hay contenido y ningun registro de quien
  lo escribio, tambien se protege, salvo que se pida `--redo`. Siempre queda copia
  en `workdir/backups/`.
- **Solo se completa lo verificado** (`utility/dod.py`).

## Estructura

```
cli.py        comandos            pipeline/    orquestador
registry.py   lee el vault        research/    fase de investigacion
state/        estado en disco     sources/     NotebookLM y su version falsa
areas/        contexto por area   synthesis/   redaccion
llm/          Groq y prompts      validation/  reglas de calidad
models/       contratos           writer/      escritura segura en el vault
```

Pruebas (sin red ni claves): `py -m pytest`
