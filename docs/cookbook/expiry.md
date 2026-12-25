# Things that expire

A certification, a domain or a subscription ends some day. The data doesn't change on that day, but what you want to show does. So store the date, and decide when you use it.

## Show only what's valid

``` pycon
>>> from datetime import date
>>> from cv import store
>>> certifications = store.load()["certifications"]
>>> def valid_on(day):
...     return lambda c: c.expires is None or c.expires >= day
>>> [c.name for c in certifications.where(valid_on(date(2026, 6, 1)))]
['Cloud Basics', 'Data Modelling']
>>> [c.name for c in certifications.where(valid_on(date(2029, 1, 1)))]
['Data Modelling']
```

On a site, use `date.today()` in `site_data.py`. The page then changes when the site is built, so build it on a schedule too.

## Get a reminder

A script can report what ends soon. `source` tells you where to look:

``` python title="expiring.py"
--8<-- "tests/usage/cookbook/expiry/expiring.py"
```

``` console
$ python expiring.py 2028-01-15
Cloud Basics expires on 2028-03-02 (certifications.csv, line 2)
```

Run it on a schedule, such as a weekly GitHub workflow.

## Pitfalls

- **A field such as `valid: true`.** It's right on the day that you write it. The date stays right.
- **A validator that rejects expired records.** Your data then becomes invalid overnight, without a change, and blocks a commit that has nothing to do with it.
