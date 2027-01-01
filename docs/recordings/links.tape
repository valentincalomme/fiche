# A link to a skill that doesn't exist
Output site/assets/recordings/links.gif
Source docs/recordings/shared/settings.tape
Set Height 255

Hide
Type `. docs/recordings/shared/project.sh example`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "sed -i 's/, markdown/, markdwon/' data/projects/personal.yaml"
Sleep 300ms
Enter
Wait
Sleep 1s

Type "fiche check"
Sleep 300ms
Enter
Wait+Screen /found/
Sleep 6s
