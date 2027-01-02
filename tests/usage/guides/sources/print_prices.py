from prices import Book, Rate, store

data = store.load()
for book in data[Book]:
    for rate in data[Rate]:
        print(book.title, rate.country, round(book.price * (1 + rate.rate / 100), 2))
