from cv import Certification

from fiche import Collection, Store, slug

store = Store(
    certifications=Collection(Certification, generate=slug("name"), unique="name"),
)
