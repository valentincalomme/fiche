# Projects

{% for project in projects.where(status="active") %}
- **{{ project.name }}**: {{ project.summary }} (since {{ project.started.year }})
{% endfor %}
