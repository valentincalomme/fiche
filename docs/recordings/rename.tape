# A new ID, also in the records that link to it
Output site/assets/recordings/rename.gif
Source docs/recordings/shared/settings.tape
Set Height 635

Hide
Type `. docs/recordings/shared/project.sh example`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "fiche rename projects recipe-site recipes"
Sleep 300ms
Enter
Wait+Screen /y.N\)/
Sleep 2s
Type "y"
Enter
Wait+Screen /changed data.notes/
Sleep 2s

Type "git diff -U0"
Sleep 300ms
Enter
Wait+Screen /\+- id: recipes/
Sleep 6s
