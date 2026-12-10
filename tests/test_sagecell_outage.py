import pytest

import sagecell_client


def test_outage_counter_increments_on_both_entry_points(monkeypatch):
    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(sagecell_client, "run_sagecell_events", boom)
    monkeypatch.setattr(sagecell_client.time, "sleep", lambda s: None)
    before = sagecell_client.outages
    with pytest.raises(RuntimeError, match="Kernel execution failed"):
        sagecell_client.run_sagecell("1", retries=2)
    with pytest.raises(RuntimeError, match="Kernel execution failed"):
        sagecell_client.run_sagecell_rich("1", retries=2)
    assert sagecell_client.outages == before + 2
