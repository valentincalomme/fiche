# Projects

{% for project in projects %}
- **{{ project.name }}**, since {{ project.started.year }}
{% endfor %}
