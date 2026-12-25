# Projects

{% for project in projects %}
## {{ project.name }}

{{ project.summary }}

*{{ project.status | capitalize }}, started in {{ project.started.year }}. Uses {{ skill_names(project) }}.*
{% endfor %}
