# Edit in your browser

``` bash
fiche edit
```

This opens a page that runs on your own computer, where you can add, change and delete records. Review and commit the result as usual.

Press Ctrl+C in the terminal to stop. The page has another address each time, unless you choose one with `--port 8000`. If you change your models, start the command again.

## Change a record

Choose a collection, and then the record that you want to change.

- Fields with fixed values and links to other records have a list to choose from. A date has a calendar.
- A list of texts has one on each line. Nested data is written as YAML, such as `{city: Ghent}`.
- Problems are shown next to their record. You can correct an invalid record here too.
- **Save** does the same as [`fiche set`](rename-delete.md#change-a-field). Your file keeps its comments, and nothing is written if a value doesn't fit the model.
- An empty field is removed from the file, and gets its default.
- The text of a [Markdown](markdown.md) file has a large box, if the collection has a `body`. [Required headings](markdown.md#require-headings) are checked when you save. The text may be empty, unless your model forbids it.
- If the file has changed since you opened the form, you are asked to reload instead of losing that change.

If you leave a form with changes that aren't saved, the page warns you once. Leave again to lose them.

## Add a record

Choose **Add a record** above the table.

- It follows the same rules as [`fiche add`](add.md). Nothing is written until every field is right, and no other record has the same ID.
- Leave the ID empty if fiche [makes it for you](ids.md). The form says when it does.
- If the collection leaves open [where new records go](add.md#where-new-records-go), the form starts with **Save in**. Choose a file from the list, or type a new name that fits the pattern. A Markdown file always needs a new name, because it holds one record.
- The text of a new Markdown file starts with the headings that it must have.
- You can also add records to a collection without a [`Key`](ids.md).

## Delete a record

Open the record and choose **Delete** at the bottom. The page first lists everything that this deletes and changes, and nothing happens until you choose **Yes, delete**.

- It follows the same rules as [`fiche delete`](rename-delete.md#delete-a-record). [`on_delete`](rename-delete.md#say-what-a-deletion-does) says what happens to records that link to this one, so the page can also refuse.
- If a deletion would do something else by the time you confirm, you see the new list and are asked again. If the record itself changed, you are asked to reload.
- After a deletion, the page names records that nothing uses anymore, in collections where they [must be used](links.md#records-that-must-be-used).
- All records must be valid first, because links can't be judged otherwise.
- The last file of a collection can't be removed this way.

## In VS Code

To keep the page inside VS Code, run `fiche edit --no-browser` in its terminal. Then choose **Simple Browser: Show** in the Command Palette, and paste the address.

## What it can't do yet

- Change an ID. [`fiche rename`](rename-delete.md#change-an-id) also changes the links to it.
- Change or delete records of a collection without a [`Key`](ids.md). You can look at them.
- Add or delete several records at once. Use [`fiche import`](add.md#many-records-from-another-file) and [`fiche delete`](rename-delete.md#delete-a-record).

## Is it safe?

The page is only reachable from your own computer, and other websites that you have open can't use it. But it has no password, so don't run it on a computer where you don't trust the other users.
