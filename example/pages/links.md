# Useful links

{% for group in links | groupby("category") %}
## {{ group.grouper | capitalize }}

{% for link in group.list %}
- [{{ link.title }}]({{ link.url }})
{% endfor %}
{% endfor %}
