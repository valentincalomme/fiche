"""Gives every page of the site the records, by the names in the store."""

from typing import Any

from cv import store


def define_env(env: Any) -> None:
    data = store.load()
    for name, records in data.items():
        env.variables[name] = records

    @env.macro
    def skill_names(project: Any) -> str:
        return ", ".join(data["skills"].get(skill).name for skill in project.skills)
