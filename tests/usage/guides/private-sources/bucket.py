from dataclasses import dataclass
from typing import Annotated
from urllib.parse import urlsplit

import boto3
from pydantic import Field

from fiche import Connector, File, Key, Record, Store


@dataclass(frozen=True)
class S3(Connector):
    profile: str

    def read(self, address: str) -> bytes:
        place = urlsplit(address)
        s3 = boto3.Session(profile_name=self.profile).client("s3")
        try:
            found = s3.get_object(Bucket=place.netloc, Key=place.path[1:])
            return found["Body"].read()
        except s3.exceptions.ClientError as error:
            raise OSError(str(error)) from error


supplier = Store(File("s3://supplier-exports/prices.csv", connector=S3("bookshop")))


@supplier.collection("prices.csv")
class Price(Record, extra="ignore"):
    isbn: Annotated[str, Key()]
    price: Annotated[float, Field(gt=0)]
