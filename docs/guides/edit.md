# Edit in your browser

``` bash
fiche edit
```

This opens a page that runs on your own computer. Choose a collection, and then the record that you want to change.

- Fields with fixed values and links to other records have a list to choose from. A date has a calendar.
- A list of texts has one on each line. Nested data is written as YAML, such as `{city: Ghent}`.
- Problems are shown next to their record. You can correct an invalid record here too.
- **Save** does the same as [`fiche set`](rename-delete.md#change-a-field). Your file keeps its comments, and nothing is written if a value doesn't fit the model.
- An empty field is removed from the file, and gets its default.
- If the file has changed since you opened the form, you are asked to reload instead of losing that change.

Review and commit the change as usual. Press Ctrl+C in the terminal to stop. The page has another address each time, unless you choose one with `--port 8000`.

If you leave a form with changes that aren't saved, the page warns you once. Leave again to lose them.

To keep the page inside VS Code, run `fiche edit --no-browser` in its terminal. Then choose **Simple Browser: Show** in the Command Palette, and paste the address.

## What it can't do yet

- Add or delete records. Use [`fiche add`](add.md) and [`fiche delete`](rename-delete.md#delete-a-record).
- Change an ID. [`fiche rename`](rename-delete.md#change-an-id) also changes the links to it.
- Change records of a collection without a [`Key`](ids.md). You can look at them.
- Change the text below the fields of a [Markdown](markdown.md) file.

If you change your models, start the command again.

## Is it safe?

The page is only reachable from your own computer, and other websites that you have open can't use it. But it has no password, so don't run it on a computer where you don't trust the other users.
