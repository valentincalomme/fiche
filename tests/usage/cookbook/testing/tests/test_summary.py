from datetime import date

from cv import Project


def summary(projects):
    return ", ".join(p.name for p in projects if p.status == "active")


def test_summary_leaves_out_finished_projects():
    common = {"summary": "", "started": date(2026, 1, 1)}
    projects = [
        Project(id="a", name="A", status="active", **common),
        Project(id="b", name="B", status="finished", **common),
    ]
    assert summary(projects) == "A"
