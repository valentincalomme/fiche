# Data from a spreadsheet

You have a list in Excel or Google Sheets, and want it in files that are checked and versioned. Save the sheet as CSV first.

``` csv title="export.csv"
--8<-- "tests/usage/cookbook/spreadsheet/export.csv"
```

## See what doesn't fit

Map the columns to your fields, and use `--dry-run` until it works. The demo's certifications have an ID that you write yourself, and the sheet has none. A [`Collection` can add rules](../guides/plain-models.md#add-rules-to-a-class) to those of the class, so a store for the import makes the IDs from the name:

``` python title="cv_import.py"
--8<-- "tests/usage/cookbook/spreadsheet/cv_import.py"
```

``` console
$ fiche import certifications export.csv --store cv_import.py --map Certificate=name --map "Given by=issuer" --map Date=issued --map "Valid until=expires" --map Notes= --dry-run
nothing was added:
  export.csv: line 4: issued: Input should be a valid date or datetime, invalid character in year
  export.csv: line 3: name: 'Cloud Basics' is already used in data/certifications.csv, line 2
```

Two problems, and nothing was written. One date is in another notation, and one certification is already in your file.

## Import it

Correct the date, and skip what you have:

``` console
$ perl -pi -e 's|12/06/2024|2024-06-12|' export.csv
$ fiche import certifications export.csv --store cv_import.py --map Certificate=name --map "Given by=issuer" --map Date=issued --map "Valid until=expires" --map Notes= --on-duplicate skip
changed data/certifications.csv
2 records added, 1 skipped as duplicates
$ cat data/certifications.csv
id,name,issuer,issued,expires
cloud-basics,Cloud Basics,Example Institute,2025-03-02,2028-03-02
data-modelling,Data Modelling,Example Academy,2024-11-20,
git-basics,Git Basics,Example Academy,2023-05-12,
data-ethics,Data Ethics,Example Academy,2024-06-12,
```

## Pitfalls

- **Dates such as 12/06/2024.** Nobody can tell the day from the month. Set the column's format to `yyyy-mm-dd` in the spreadsheet before you save it.
- **Keeping the spreadsheet in use.** Two sources will disagree. Delete it, or make it a copy that you export from your files.
- **Importing again with generated IDs.** `slug` would give the second copy a new ID, such as `git-basics-2`. That's why this collection also has `unique="name"`.
- **Notes that you leave out.** `--map Notes=` drops the column. Look through it first.
