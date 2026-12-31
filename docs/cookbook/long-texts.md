# Long texts

Some records are mostly prose: a project report, a talk, a recipe. A paragraph inside YAML is unpleasant to write. Give each one a Markdown file, with the facts in the front matter.

## Model

``` python title="reports.py"
--8<-- "tests/usage/cookbook/long-texts/reports.py"
```

The headings keep reports comparable: each has a problem and a result, and whatever it needs in between.

``` markdown title="reports/photo-sorter.md"
--8<-- "tests/usage/cookbook/long-texts/reports/photo-sorter.md"
```

``` console
$ fiche check --store reports.py
reports/photo-sorter.md: front matter: text: '## Result' is missing
1 problem found
```

"Outcome" is allowed as one of the headings in between, so the message only says what's missing. After you rename "Outcome" to "Result", the check passes.

``` console
$ perl -pi -e 's/## Outcome/## Result/' reports/photo-sorter.md
$ fiche check --store reports.py
1 collection, 1 record, no problems
```

In a terminal, `fiche add reports` asks for the title and the date, and then opens your editor with the required headings in place.

## Use the text

`text` holds the Markdown below the front matter. In a [Zensical page](website.md#zensical), `{{ report.text }}` shows it as part of the page.

``` pycon
>>> from reports import store
>>> store.load()["reports"].get("photo-sorter").text.splitlines()[1]
'# Photo sorter'
```

## Pitfalls

- **Repeating facts in the text.** If the end date is in the front matter and in a sentence, one of them will be wrong some day.
- **Demanding too many headings.** People fill sections that they don't need with nothing. Require only what every reader looks for.
- **Expecting a check of the content.** An empty section passes. `Headings` only looks at the headings.
