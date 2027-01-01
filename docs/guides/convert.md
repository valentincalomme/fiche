# Change format or layout

## To another format

``` console
$ fiche convert certifications --to yaml
removed data/certifications.csv
added data/certifications.yaml
2 records converted
now set the pattern of certifications to "certifications.yaml" in cv.py
$ cat data/certifications.yaml
- id: cloud-basics
  name: Cloud Basics
  issuer: Example Institute
  issued: 2025-03-02
  expires: 2028-03-02
- id: data-modelling
  name: Data Modelling
  issuer: Example Academy
  issued: 2024-11-20
```

Each file keeps its name and gets another extension. The last line tells you what to change in your Python file. Until you do, `check` reports that no files match. If the pattern still fits, such as `links/*`, there is nothing to change and no such line.

Files that already have the format stay as they are.

## Split or merge files

Use `--into` with a path, relative to the folder of the store. Fields between braces give each record its own file:

<img src="../assets/recordings/convert.gif" alt="A terminal, where fiche convert turns one file with two projects into a file for each.">

``` console
$ fiche convert projects --into 'projects/{id}.yaml'
removed data/projects/personal.yaml
added data/projects/recipe-site.yaml
added data/projects/photo-sorter.yaml
2 records converted
$ ls data/projects
photo-sorter.yaml
recipe-site.yaml
```

A path without braces puts all records in one file, in the order of [`sort`](tidy.md#sorting) if the collection has it. The format follows from the extension, so you can change both at once:

``` console
$ fiche convert links --into links.jsonl
removed data/links/python.yaml
removed data/links/web.yaml
added data/links.jsonl
3 records converted
now set the pattern of links to "links.jsonl" in cv.py
```

## Nothing gets lost

The new files are read back and compared with the old records before anything is written. A conversion is refused if:

- the new format can't hold a value, such as a list in CSV
- a file has comments, which can't be carried over. Add `--drop-comments` if you don't need them.
- a file holds something besides the records
- two records, or two files, would end up in the same file
- an ID can't be used in a file name, such as one with a `/`
- a new file already exists

``` console
$ git checkout -q . && git clean -fdq
$ fiche convert projects --to csv
data/projects/personal.csv: skills: a CSV cell can't hold a list or nested data
```

Use `--dry-run` to see the result first.

## Commit it

After changing the pattern in your Python file, [`fiche commit`](commits.md) recognises the conversion and reports that the records are the same. Commit the Python file along with it, or right after.
