from cv import store


def test_data_is_valid():
    assert store.check() == []


def test_one_project_is_active():
    active = store.load()["projects"].where(status="active")
    assert len(active) >= 1, "the home page needs an active project"


def test_certifications_end_after_they_start():
    for c in store.load()["certifications"]:
        assert c.expires is None or c.expires > c.issued, c.name
