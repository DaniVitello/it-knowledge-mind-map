"""Adaptador de NotebookLM contra un cliente falso: descubrir fuentes antes de preguntar."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace as NS

import pytest

from models import ConceptMeta, ResearchQuestion
from sources import backend as B
from sources import notebook as N


class Cliente:
    def __init__(self, hallazgos):
        self.hallazgos, self.fuentes, self.busquedas, self.preguntas = hallazgos, [], [], []
        self.notebooks = NS(create=self._crear, list=self._lista, get=self._obtener, delete=self._borrar)
        self.research = NS(start=self._start, wait_for_completion=self._wait, import_sources=self._importar)
        self.sources = NS(list=self._listar, wait_for_sources=self._esperar, get=self._una, add_url=self._agregar)
        self.chat = NS(ask=self._ask)
        self.borrados = []

    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def _crear(self, titulo): return NS(id="nb1")
    async def _lista(self): return []
    async def _obtener(self, i): return NS(id=i)
    async def _borrar(self, i): self.borrados.append(i)

    async def _start(self, nb, query, source="web", mode="fast"):
        self.busquedas.append(query)
        return NS(task_id=f"t{len(self.busquedas)}")

    async def _wait(self, nb, task_id=None, *, timeout=0, initial_interval=0):
        i = int(task_id[1:]) - 1
        return NS(status="completed", sources=tuple(self.hallazgos[i]) if i < len(self.hallazgos) else ())

    async def _importar(self, nb, task_id, fuentes):
        for f in fuentes:
            self.fuentes.append(NS(id=f"s{len(self.fuentes) + 1}", url=f.url, title=f.title, is_error=False))
        return [{"id": f.id} for f in self.fuentes]

    async def _listar(self, nb): return list(self.fuentes)
    async def _esperar(self, nb, ids, timeout=0): return []
    async def _una(self, nb, i): return next(f for f in self.fuentes if f.id == i)
    async def _agregar(self, nb, url, title=None): raise AssertionError("no hay semillas")

    async def _ask(self, nb, texto):
        assert self.fuentes, "se pregunto a un notebook vacio"
        self.preguntas.append(texto)
        return NS(answer="respuesta", references=[NS(source_id="s1", cited_text="cita")])


def web(*urls):
    return [NS(url=u, title=u) for u in urls]


CONCEPTO = ConceptMeta(id="net-01-vlan", title="VLAN", area="Networking / Internet", note_path="x.md",
                       key_ideas=["Segmentación"], preferred_domains=["cloudflare.com", "rfc-editor.org"])


def investigar(cliente, monkeypatch, tmp_path):
    monkeypatch.setattr(N, "_notebooklm_module", lambda: None)
    b = N.NotebookLMBackend.__new__(N.NotebookLMBackend)
    monkeypatch.setattr(N, "_notebooklm_module", lambda: NS())
    b.__init__({"workdir": str(tmp_path)}, backoff_seconds=[0], sleep=lambda s: asyncio.sleep(0))
    b._client_context = lambda: cliente
    monkeypatch.setattr(N, "_map_library_error", lambda e, op, t: B.BackendError(f"{op}: {e!r}"))
    pregunta = ResearchQuestion(qid="a1", group="a", text="Que es")
    return b, lambda: asyncio.run(b.research(CONCEPTO, {"questions": [pregunta], "delete_notebook_after": False}))


def test_busca_importa_y_clasifica_fuentes_antes_de_preguntar(monkeypatch, tmp_path):
    c = Cliente([web("https://blog.example.com/a", "https://www.cloudflare.com/vlan", "https://datatracker.ietf.org/doc/1",
                     "https://www.rfc-editor.org/rfc1")])
    _, correr = investigar(c, monkeypatch, tmp_path)
    r = correr()
    assert "VLAN" in c.busquedas[0] and "Segmentación" in c.busquedas[0]
    assert len(c.busquedas) == 1
    # Primero los dominios preferidos del area.
    assert [f.url for f in c.fuentes[:2]] == ["https://www.cloudflare.com/vlan", "https://www.rfc-editor.org/rfc1"]
    niveles = {s.url: s.level for s in r.sources}
    assert niveles["https://www.cloudflare.com/vlan"] == 1 and niveles["https://blog.example.com/a"] == 3
    assert r.sources[0].is_preferred_domain and len(r.sources) == 4


def test_si_faltan_fuentes_confiables_hace_una_segunda_busqueda(monkeypatch, tmp_path):
    c = Cliente([web("https://blog.example.com/a"), web("https://blog.example.com/a", "https://cloudflare.com/b", "https://rfc-editor.org/c")])
    _, correr = investigar(c, monkeypatch, tmp_path)
    r = correr()
    assert len(c.busquedas) == 2 and "cloudflare.com" in c.busquedas[1]
    assert sorted(s.url for s in r.sources) == ["https://blog.example.com/a", "https://cloudflare.com/b", "https://rfc-editor.org/c"]


def test_sin_resultados_falla_y_limpia_el_notebook(monkeypatch, tmp_path):
    c = Cliente([])
    _, correr = investigar(c, monkeypatch, tmp_path)
    with pytest.raises(B.BackendError, match="fuentes"):
        correr()
    assert c.preguntas == [] and c.borrados == ["nb1"]


def test_el_corte_por_fallos_se_vuelve_a_probar_pasada_la_espera(monkeypatch, tmp_path):
    c = Cliente([web("https://cloudflare.com/a", "https://rfc-editor.org/b")])
    b, correr = investigar(c, monkeypatch, tmp_path)
    reloj = [1000.0]
    b._clock = lambda: reloj[0]
    b.consecutive_failures, b._opened_at = 3, 1000.0
    with pytest.raises(B.BackendCircuitOpenError):
        correr()
    reloj[0] += b.circuit_cooldown_s + 1
    assert correr().sources and b.consecutive_failures == 0
