from prices import Book, Rate, store

data = store.load()
for book in data[Book]:
    for rate in data[Rate]:
        print(book.title, round(book.price * rate.rate, 2), rate.currency)
