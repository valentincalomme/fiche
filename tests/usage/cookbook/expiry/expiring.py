import sys
from datetime import date, timedelta

from cv import store

today = date.fromisoformat(sys.argv[1]) if sys.argv[1:] else date.today()
certifications = store.load()["certifications"]
for c in certifications:
    if c.expires and today <= c.expires <= today + timedelta(days=90):
        source = certifications.source(c)
        print(f"{c.name} expires on {c.expires} ({source.path.name}, {source.position})")
