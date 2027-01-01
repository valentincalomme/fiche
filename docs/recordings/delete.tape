# A deletion that is refused, and one that changes another record
Output site/assets/recordings/delete.gif
Source docs/recordings/shared/settings.tape
Set Height 445

Hide
Type `. docs/recordings/shared/project.sh example`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "fiche delete projects recipe-site"
Sleep 300ms
Enter
Wait+Screen /still refer to it/
Sleep 4s

Type "fiche delete skills markdown"
Sleep 300ms
Enter
Wait+Screen /y.N\)/
Sleep 3s
Type "y"
Enter
Wait+Screen /changed data.projects/
Sleep 2s

Type "grep skills data/projects/personal.yaml"
Sleep 300ms
Enter
Wait+Screen /  skills: \[python\]\n/
Sleep 5s
