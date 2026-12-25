"""NotebookLM adapter against a fake client: discover sources before asking."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace as NS

import pytest

from models import ConceptMeta, ResearchQuestion
from sources import backend as B
from sources import notebook as N


class FakeClient:
    def __init__(self, findings):
        self.findings, self.added_sources, self.searches, self.asked = findings, [], [], []
        self.notebooks = NS(create=self._create, list=self._list_notebooks, get=self._get, delete=self._delete)
        self.research = NS(start=self._start, wait_for_completion=self._wait, import_sources=self._import)
        self.sources = NS(list=self._list_sources, wait_for_sources=self._wait_for_sources, get=self._get_source, add_url=self._add_url)
        self.chat = NS(ask=self._ask)
        self.deleted = []

    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def _create(self, title): return NS(id="nb1")
    async def _list_notebooks(self): return []
    async def _get(self, i): return NS(id=i)
    async def _delete(self, i): self.deleted.append(i)

    async def _start(self, nb, query, source="web", mode="fast"):
        self.searches.append(query)
        return NS(task_id=f"t{len(self.searches)}")

    async def _wait(self, nb, task_id=None, *, timeout=0, initial_interval=0):
        i = int(task_id[1:]) - 1
        return NS(status="completed", sources=tuple(self.findings[i]) if i < len(self.findings) else ())

    async def _import(self, nb, task_id, added_sources):
        for f in added_sources:
            self.added_sources.append(NS(id=f"s{len(self.added_sources) + 1}", url=f.url, title=f.title, is_error=False))
        return [{"id": f.id} for f in self.added_sources]

    async def _list_sources(self, nb): return list(self.added_sources)
    async def _wait_for_sources(self, nb, ids, timeout=0): return []
    async def _get_source(self, nb, i): return next(f for f in self.added_sources if f.id == i)
    async def _add_url(self, nb, url, title=None): raise AssertionError("there are no seed URLs")

    async def _ask(self, nb, text):
        assert self.added_sources, "asked an empty notebook"
        self.asked.append(text)
        return NS(answer="respuesta", references=[NS(source_id="s1", cited_text="cita")])


def web(*urls):
    return [NS(url=u, title=u) for u in urls]


CONCEPT = ConceptMeta(id="net-01-vlan", title="VLAN", area="Networking / Internet", note_path="x.md",
                       key_ideas=["Segmentación"], preferred_domains=["cloudflare.com", "rfc-editor.org"])


def prepare_research(client, monkeypatch, tmp_path):
    monkeypatch.setattr(N, "_notebooklm_module", lambda: None)
    b = N.NotebookLMBackend.__new__(N.NotebookLMBackend)
    monkeypatch.setattr(N, "_notebooklm_module", lambda: NS())
    b.__init__({"workdir": str(tmp_path)}, backoff_seconds=[0], sleep=lambda s: asyncio.sleep(0))
    b._client_context = lambda: client
    monkeypatch.setattr(N, "_map_library_error", lambda e, op, t: B.BackendError(f"{op}: {e!r}"))
    question = ResearchQuestion(qid="a1", group="a", text="Que es")
    return b, lambda: asyncio.run(b.research(CONCEPT, {"questions": [question], "delete_notebook_after": False}))


def test_searches_imports_and_classifies_sources_before_asking(monkeypatch, tmp_path):
    c = FakeClient([web("https://blog.example.com/a", "https://www.cloudflare.com/vlan", "https://datatracker.ietf.org/doc/1",
                     "https://www.rfc-editor.org/rfc1")])
    _, run_research = prepare_research(c, monkeypatch, tmp_path)
    r = run_research()
    assert "VLAN" in c.searches[0] and "Segmentación" in c.searches[0]
    assert len(c.searches) == 1
    # The area's preferred domains come first.
    assert [f.url for f in c.added_sources[:2]] == ["https://www.cloudflare.com/vlan", "https://www.rfc-editor.org/rfc1"]
    levels = {s.url: s.level for s in r.sources}
    assert levels["https://www.cloudflare.com/vlan"] == 1 and levels["https://blog.example.com/a"] == 3
    assert r.sources[0].is_preferred_domain and len(r.sources) == 4


def test_searches_again_when_trusted_sources_are_missing(monkeypatch, tmp_path):
    c = FakeClient([web("https://blog.example.com/a"), web("https://blog.example.com/a", "https://cloudflare.com/b", "https://rfc-editor.org/c")])
    _, run_research = prepare_research(c, monkeypatch, tmp_path)
    r = run_research()
    assert len(c.searches) == 2 and "cloudflare.com" in c.searches[1]
    assert sorted(s.url for s in r.sources) == ["https://blog.example.com/a", "https://cloudflare.com/b", "https://rfc-editor.org/c"]


def test_no_results_fails_and_cleans_up_the_notebook(monkeypatch, tmp_path):
    c = FakeClient([])
    _, run_research = prepare_research(c, monkeypatch, tmp_path)
    with pytest.raises(B.BackendError, match="fuentes"):
        run_research()
    assert c.asked == [] and c.deleted == ["nb1"]


def test_open_circuit_is_tried_again_after_the_cooldown(monkeypatch, tmp_path):
    c = FakeClient([web("https://cloudflare.com/a", "https://rfc-editor.org/b")])
    b, run_research = prepare_research(c, monkeypatch, tmp_path)
    clock = [1000.0]
    b._clock = lambda: clock[0]
    b.consecutive_failures, b._opened_at = 3, 1000.0
    with pytest.raises(B.BackendCircuitOpenError):
        run_research()
    clock[0] += b.circuit_cooldown_s + 1
    assert run_research().sources and b.consecutive_failures == 0
