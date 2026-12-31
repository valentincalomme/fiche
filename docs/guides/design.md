# Designing your data

A collection is all records of one class. The class decides what they look like and where they live. These are the rules of thumb behind the tutorial and the cookbook. No choice is final: fiche can [rename](rename-delete.md), [convert](convert.md) and [check](tidy.md) later.

## Collections

- **One collection per kind of thing.** Projects, certifications and links are three collections. If half of the fields only apply to some of the records, you have two kinds.
- **Plural, lowercase names:** `projects`, `links`. You type them in commands, and they become file names and table names.
- **A thing that other records mention deserves a collection.** A skill that is only a word can stay a list of text. Once you want to spell it the same way everywhere, or give it a name and a page, make it a collection and [link to it](links.md).

## Fields

- **Keep unknown fields an error,** as they are in a `Record`. Otherwise a typo is ignored, and the field you meant keeps its default.
- **Use the narrowest type.** `date` over `str`, `HttpUrl` over `str`, and `Literal["planned", "active"]` over free text. Each one is a check, a suggestion in your editor and a question that the [wizard](add.md) can ask better.
- **Require what you always know.** A field with a default is a field that people forget.
- **Leave out what can be calculated.** Store the start date and not the number of years. A property on the model can work it out.
- **Describe a field that needs explaining.** `Field(description=...)` shows up in the editor and in the wizard.

## IDs

| Situation | Choice |
| --- | --- |
| Other records link to it, or it has a page of its own | `Annotated[str, Key(slug("name"))]` |
| Something in it is already unique, such as a URL | `Annotated[HttpUrl, Unique()]`, and no ID |
| Two records may be the same | Neither |

- **Readable IDs over random ones.** You read and type them in links. `skills: [python]` says more than a UUID.
- **An ID is a promise.** Pages and records refer to it, so don't change it because the name changed.

[IDs and duplicates](ids.md) has all the settings.

## Files

| Layout | Suits |
| --- | --- |
| One file | Up to a few hundred short records that you want to see as a whole |
| Several files | A long list with a natural division, such as links by subject. The division is only for you: fiche doesn't store it. |
| One file per record | Long texts, or records that several people edit at once |

- **Start with one file.** Splitting it later is [one command](convert.md).
- **Don't let a folder carry meaning.** If the subject matters, make it a field. Moving a file then never changes the data.

## Formats

| Format | Suits | Watch out for |
| --- | --- | --- |
| YAML | Most lists that people write | Unquoted text that looks like a number or `yes` |
| CSV | Short, flat records, also edited in a spreadsheet | No lists or nested data, no comments |
| Text | Single values, such as links or e-mail addresses | One field only, no comments |
| TOML | Few records, with strict types | Long lists become long files |
| Markdown | Records that are mostly text | One record per file |
| JSON, JSON Lines | Data that a program writes | No comments |

Each collection can have its own. [File formats](../reference/formats.md) has the exact rules.

## Links

- **Store a link on one side only.** A project lists its skills, and the skill doesn't list its projects. You can always look the other way in Python or SQL.
- **Choose `on_delete` by asking what's left.** A task without its project makes no sense: `cascade`. A project without one of its skills is still a project: `clear`. If you're not sure, keep `restrict`, which refuses.
- **Use `must_be_referenced` for lists that only exist to be used,** such as skills or tags. It finds the ones that nobody uses any more.

## Changing the model

Adding an optional field or a new allowed value is safe. Anything stricter can make old records invalid, and `fiche check` then lists which. The recipe [A model that changes](../cookbook/changing-model.md) shows how to go about it.
