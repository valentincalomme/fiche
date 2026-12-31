def to_pay(database, customer):
    """What a customer still has to pay, in cents."""
    query = "SELECT sum(cents) FROM orders WHERE customer = ? AND status = 'sent'"
    (total,) = database.execute(query, [customer]).fetchone()
    return total or 0
