"""006 T603 (FR-TOKEN-1): the `llm_source(source_id)` context scope, the twin of `llm_priority`."""

import threading
import uuid

from app.core.llm_usage import current_source, llm_source


def test_outside_any_scope_there_is_no_source():
    assert current_source() is None


def test_a_scope_sets_and_restores_the_source():
    a, b = uuid.uuid4(), uuid.uuid4()
    with llm_source(a):
        assert current_source() == a
        with llm_source(b):
            assert current_source() == b
        assert current_source() == a  # nested scopes restore the outer value
    assert current_source() is None


def test_a_scope_is_restored_when_the_block_raises():
    a = uuid.uuid4()
    try:
        with llm_source(a):
            raise RuntimeError("x")
    except RuntimeError:
        pass
    assert current_source() is None


def test_a_scope_does_not_leak_to_another_thread():
    a = uuid.uuid4()
    seen: list = []
    with llm_source(a):
        thread = threading.Thread(target=lambda: seen.append(current_source()))
        thread.start()
        thread.join()
    assert seen == [None]
