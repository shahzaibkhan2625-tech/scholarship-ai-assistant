"""004 T578 (FR-INDEX-5, R-1): the embedding model and its 768 dimension are unchanged by feature 004.

The default model name is a setting (`core/config.py`), the dimension is the fixed constant of `core/llm.py` that the stored
vectors depend on, and the provider call asks for exactly that size. Feature 004 changed the payloads and the ids of points,
never the vectors."""


from app.core import llm, llm_gate
from app.core.config import Settings
from tests.qdrant_fake import FakeEmbedProvider


def test_the_default_embedding_model_and_dimension_are_unchanged():
    assert Settings.model_fields["llm_embedding_model"].default == "models/gemini-embedding-001"
    assert llm.EMBEDDING_DIMENSIONS == 768


def test_the_provider_is_asked_for_the_same_dimension(monkeypatch):
    seen = {}

    class Provider(FakeEmbedProvider):
        def embed_content(self, *, model, contents, config=None):
            seen["model"], seen["dimensions"] = model, config.output_dimensionality
            return super().embed_content(model=model, contents=contents, config=config)

    class Allow:
        def acquire(self, *a):
            return None

        def report_provider_error(self, *a):
            return None

    monkeypatch.setattr(llm, "get_gemini_client", lambda: Provider())
    llm_gate.install_gate(Allow())
    try:
        with llm_gate.llm_priority(llm_gate.Priority.BACKFILL):
            vectors = llm.embed_texts(["a", "b"])
    finally:
        llm_gate.install_gate(None)
    assert seen["dimensions"] == 768 and seen["model"] == llm.settings.llm_embedding_model
    assert len(vectors) == 2 and all(len(v) == 768 for v in vectors)


def test_the_vector_store_collection_size_is_the_same_constant():
    import inspect

    from app.data.vectors import qdrant_client

    source = inspect.getsource(qdrant_client.ensure_collection)
    assert "EMBEDDING_DIMENSIONS" in source and "768" not in source  # one source of truth for the size
