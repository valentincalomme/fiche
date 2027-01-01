# Records from another file, where one is there already
Output site/assets/recordings/import.gif
Source docs/recordings/shared/settings.tape
Set Height 715

Hide
Type `. docs/recordings/shared/project.sh example tests/usage/guides/add`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "cat bookmarks.csv"
Sleep 300ms
Enter
Wait+Screen /Name.*\n.*\n/
Sleep 2s

Type "fiche import links bookmarks.csv --file links/python.yaml \"
Enter
Type "  --map Name=title --map Address=url --map Clicks= --on-duplicate skip"
Sleep 300ms
Enter
Wait+Screen /1 record added/
Sleep 3s

Type "git diff"
Sleep 300ms
Enter
Wait+Screen /\+- title/
Sleep 6s
