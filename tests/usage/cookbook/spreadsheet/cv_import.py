from cv import DATA, Certification

from fiche import Collection, Store, slug

store = Store(
    certifications=Collection(
        Certification,
        "certifications.csv",
        root=DATA,
        generate=slug("name"),
        unique="name",
    )
)
