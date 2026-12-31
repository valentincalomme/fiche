# Security

## Report a vulnerability

Please don't open an issue for it, because everyone can read those. [Report it privately](https://github.com/valentincalomme/fiche/security/advisories/new) instead. You need a GitHub account, and only you and the maintainers can see what you send.

Describe what someone could do with it, and how to repeat it: the command, the version of fiche, and a small model and data file. Leave out data that isn't yours to share.

We answer in the private report, and work out a fix with you there. Once a version with the fix is on PyPI, we publish what was wrong, and name you if you want that.

## Which versions get fixes

Only the newest one on PyPI, which can be a trial version such as `0.1.0rc1`. Fixes come in a new version.

## What counts

fiche reads data files that other people may have written, for example in a pull request. Such a file should not be able to do harm. For example, these are vulnerabilities:

- a data file that makes fiche run code
- a record that makes fiche write or delete files outside the folder of its collection
- a data file that puts its own commands into the output of the GitHub Action

These are not:

- fiche runs the Python file that holds your models, and everything it imports. Only use it with models that you trust. This matters in CI too: a pull request can change the models as well as the data.
- `$VISUAL` and `$EDITOR` name a program, and `fiche add` starts it.
- fiche accepts a wrong record, or refuses a good one. That is a [bug](https://github.com/valentincalomme/fiche/issues), unless it puts someone at risk.
