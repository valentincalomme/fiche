from cv import Certification

from fiche import Store, slug

store = Store("data")
store.add(
    Certification,
    "certifications.csv",
    name="certifications",
    generate=slug("name"),
    unique="name",
)
