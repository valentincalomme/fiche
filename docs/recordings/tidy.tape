# Files are sorted, and comments move along
Output site/assets/recordings/tidy.gif
Source docs/recordings/shared/settings.tape
Set Height 580

Hide
Type `. docs/recordings/shared/project.sh example tests/usage/guides/tidy`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "cat data/links/python.yaml"
Sleep 300ms
Enter
Wait+Screen /validation/
Sleep 3s

Type "fiche check"
Sleep 300ms
Enter
Wait+Screen /1 problem found/
Sleep 2s

Type "fiche check --fix"
Sleep 300ms
Enter
Wait+Screen /no problems/
Sleep 2s

Hide
Type "clear"
Enter
Wait
Show

Type "cat data/links/python.yaml"
Sleep 300ms
Enter
Wait+Screen /validation.\s+- title: uv/
Sleep 6s
