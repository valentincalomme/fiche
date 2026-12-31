import pytest
from records import store
from sqlmodel import Session, SQLModel, create_engine
from tables import Customer, CustomerBase, Order, OrderBase


@pytest.fixture(scope="session")
def data():
    return store.load()


@pytest.fixture
def session(data):
    engine = create_engine("sqlite://")  # in memory
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(Customer.model_validate(c.model_dump()) for c in data[CustomerBase])
        session.add_all(Order.model_validate(o.model_dump()) for o in data[OrderBase])
        session.commit()
        yield session
    engine.dispose()
