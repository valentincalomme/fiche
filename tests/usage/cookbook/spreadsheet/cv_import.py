from cv import Certification

from fiche import Store, slug

store = Store("data")
store.add(
    Certification,
    "certifications.csv",
    generate=slug("name"),
    unique="name",
)
