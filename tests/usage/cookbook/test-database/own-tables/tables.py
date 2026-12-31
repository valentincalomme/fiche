from typing import Annotated

from sqlmodel import Field, SQLModel

from fiche import Ref


class CustomerBase(SQLModel):
    id: str = Field(primary_key=True)
    name: str


class Customer(CustomerBase, table=True):
    pass


class OrderBase(SQLModel):
    id: int = Field(primary_key=True)
    customer: Annotated[str, Ref(CustomerBase)] = Field(foreign_key="customer.id")
    status: str
    cents: int = Field(ge=0)


class Order(OrderBase, table=True):
    pass
