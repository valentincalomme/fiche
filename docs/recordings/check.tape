# A mistake in a file, and the JSON after it is corrected. Also shown in the README.
Output site/assets/recordings/check.gif
Source docs/recordings/shared/settings.tape
Set Height 500

Hide
Type `. docs/recordings/shared/project.sh tests/usage/quickstart tests/usage/quickstart/step1`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "cat links.yaml"
Sleep 300ms
Enter
Wait+Screen /url: docs/
Sleep 2s

Type "fiche check"
Sleep 300ms
Enter
Wait+Screen /1 problem found/
Sleep 4s

Type "sed -i 's|docs|https://docs|' links.yaml"
Sleep 300ms
Enter
Wait
Sleep 1s

Type "fiche check"
Sleep 300ms
Enter
Wait+Screen /no problems/
Sleep 2s

Type "fiche export build"
Sleep 300ms
Enter
Wait+Screen /2 records\n/
Sleep 5s
