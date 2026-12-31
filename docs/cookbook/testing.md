# Testing

`fiche check` knows your model. Some rules are about more than one record, or about your site, and a test is the best place for those.

## The data is valid

``` python title="tests/test_data.py"
--8<-- "tests/usage/cookbook/testing/tests/test_data.py"
```

``` console
$ python -m pytest -q -p no:cacheprovider tests
...                                                                      [100%]
3 passed in 0.01s
```

If a rule is about a single record, such as the last one here, a validator on the model is better. `fiche check`, the wizard and an import then apply it too:

``` python
from pydantic import model_validator


@store.collection("certifications.csv", name="certifications")
class Certification(BaseModel):
    issued: date
    expires: date | None = None

    @model_validator(mode="after")
    def ends_after_start(self):
        if self.expires and self.expires <= self.issued:
            raise ValueError("expires before it was issued")
        return self
```

## Code that uses the data

Give your own functions records and not files, so that a test can make them:

``` python title="tests/test_summary.py"
--8<-- "tests/usage/cookbook/testing/tests/test_summary.py"
```

``` console
$ python -m pytest -q -p no:cacheprovider tests
....                                                                     [100%]
4 passed in 0.01s
```

## Pitfalls

- **Testing exact data.** `assert len(projects) == 2` fails with every new project. Test rules, not the current list.
- **Only testing.** A test tells you later than a [hook](../guides/ci.md) and shows less than `fiche check --format github` on a pull request. Use it for what those can't see.
