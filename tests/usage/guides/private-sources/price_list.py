from shop import Book, Price, store, supplier

from fiche import Store


def price_list(prices: Store) -> dict[str, float]:
    """The books that we sell and the supplier has a price for."""
    found = {p.isbn: p.price for p in prices.load()[Price]}
    return {b.title: found[b.isbn] for b in store.load()[Book] if b.isbn in found}


if __name__ == "__main__":
    print(price_list(supplier))
