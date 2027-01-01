# Change and delete

You can edit files by hand and let `check` find what is wrong. These commands do both in one step.

## Change a field

``` console
$ fiche set projects recipe-site status=finished skills=python
changed data/projects/personal.yaml
after this, id: 'markdown' is not used by any record
$ git diff -U0
diff --git a/data/projects/personal.yaml b/data/projects/personal.yaml
index 741ec5a..421c78f 100644
--- a/data/projects/personal.yaml
+++ b/data/projects/personal.yaml
@@ -4 +4 @@
-  status: active
+  status: finished
@@ -6 +6 @@
-  skills: [python, markdown]
+  skills: [python]
```

- Write values as in [`fiche add`](add.md#one-record-without-questions).
- `skills=` without a value removes the field, so that it gets its default.
- Nothing is written if a value doesn't fit the model, or a link leads nowhere.
- Fields can be changed, added and removed at once.
- It can repair a record that is invalid now, if all of it is valid afterwards.
- In a collection with `sort`, the record moves to its new place.
- If the record has a file of its own that [`new_records`](add.md#where-new-records-go) names after the field, the file is renamed too.
- You can only change records of collections with a [`Key`](ids.md), and one record at a time.
- In [Markdown](markdown.md) files, the name of the `body` field stands for the text below the front matter. All of it is replaced, and `content=` leaves no text if that field is called `content`.

## Change an ID

<img src="../assets/recordings/rename.gif" alt="A terminal, where fiche rename asks before it changes an ID. The diff shows the new ID in the project, and in the note that refers to it.">

``` console
$ git checkout -q .
$ fiche rename projects recipe-site recipes --yes
notes Keeping a CV in Git: project -> recipes
changed data/projects/personal.yaml
changed data/notes/keeping-a-cv-in-git.md
$ git diff -U0
diff --git a/data/notes/keeping-a-cv-in-git.md b/data/notes/keeping-a-cv-in-git.md
index 356cabf..0b38bc1 100644
--- a/data/notes/keeping-a-cv-in-git.md
+++ b/data/notes/keeping-a-cv-in-git.md
@@ -4 +4 @@ published: 2026-11-08
-project: recipe-site
+project: recipes
diff --git a/data/projects/personal.yaml b/data/projects/personal.yaml
index 741ec5a..d40d0d0 100644
--- a/data/projects/personal.yaml
+++ b/data/projects/personal.yaml
@@ -1 +1 @@
-- id: recipe-site
+- id: recipes
```

- Every link to the record changes with it, in every collection.
- If the record has a file of its own that is named after the ID, the file is renamed too.
- IDs that you mention inside a text stay as they are.
- If the new ID is taken, nothing changes.
- Without `--yes`, the command asks first.

Commit a rename before you make other edits. [`fiche describe`](commits.md) can then report it as a rename. Otherwise it looks like one record that was removed and another that was added.

## Say what a deletion does

The link decides what happens to the record that holds it, through `on_delete`:

``` python
@store.collection("tasks.yaml")
class Task(Record):
    title: str
    project: Annotated[str, Ref(Project, on_delete="cascade")]
```

| `on_delete` | When the linked record is deleted |
| --- | --- |
| `"restrict"` (default) | The deletion is refused while this record exists |
| `"cascade"` | This record is deleted too |
| `"clear"` | The field is removed and gets its default. In a list, only that item goes. |

!!! warning "Use `clear` for lists"

    With `cascade` on a list, a project would be deleted as soon as one of its skills is.

## Delete a record

<img src="../assets/recordings/delete.gif" alt="A terminal, where fiche delete refuses to delete a project that a note refers to. It deletes a skill after a question, and takes it out of the project that used it.">

In the example, a note refers to the recipe site with the default, `restrict`:

``` console
$ git checkout -q .
$ fiche delete projects recipe-site --yes
nothing was deleted, because these records still refer to it:
  notes Keeping a CV in Git (data/notes/keeping-a-cv-in-git.md): project refers to recipe-site
```

Projects refer to skills with `clear`, so a skill can go:

``` console
$ fiche delete skills markdown --yes
delete skills markdown (data/skills.yaml)
change projects recipe-site (data/projects/personal.yaml): skills.1 refers to markdown
changed data/skills.yaml
changed data/projects/personal.yaml
$ git diff data/projects
diff --git a/data/projects/personal.yaml b/data/projects/personal.yaml
index 741ec5a..1f6e4b8 100644
--- a/data/projects/personal.yaml
+++ b/data/projects/personal.yaml
@@ -3,7 +3,7 @@
   summary: Static site for family recipes, built with Zensical.
   status: active
   started: 2026-02-01
-  skills: [python, markdown]
+  skills: [python]
 - id: photo-sorter
   name: Photo sorter
   summary: Sorts holiday photos into folders by date and place.
```

Without `--yes`, the command shows the same list and asks before it changes anything. In a script it stops instead of asking. `--dry-run` shows the changes.

- You can name several records: `fiche delete skills python markdown`.
- A comment directly above a deleted record goes with it.
- A file that only held this record is removed. A file with a list stays, with an empty list if nothing is left.
- The last file of a collection can't be removed this way, because a pattern without files is a problem. Remove it by hand, together with the collection.
- If a record of a [`must_be_referenced`](links.md#records-that-must-be-used) collection is no longer used after this, the command names it. `fiche prune` removes such records.

## Clean up after deleting by hand

If you remove a record in your editor, the links to it break. `fiche prune` then applies the `on_delete` rules:

``` console
$ git checkout -q .
```

``` yaml title="data/skills.yaml"
--8<-- "tests/usage/guides/rename-delete/data/skills.yaml"
```

``` console
$ fiche check
data/projects/personal.yaml: record 1 (line 1): skills.1: 'markdown' is not in skills
1 problem found
$ fiche prune --yes
change projects recipe-site (data/projects/personal.yaml): skills.1 refers to markdown
changed data/projects/personal.yaml
$ fiche check
5 collections, 9 records, no problems
```

It also deletes unused records of collections with [`must_be_referenced`](links.md#records-that-must-be-used). Links with `restrict` are left for you to solve, and listed.

`prune` doesn't run while a file can't be read or a collection has no files, because then almost every link looks broken.
