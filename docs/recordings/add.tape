# The questions of fiche add, with one wrong answer
Output site/assets/recordings/add.gif
Source docs/recordings/shared/settings.tape
Set Height 690

Hide
Type `. docs/recordings/shared/project.sh example`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "fiche add projects"
Sleep 300ms
Enter
Wait+Screen /generate\):/
Sleep 700ms
Enter
Wait+Screen /name:/
Sleep 700ms
Type "Garden log"
Sleep 300ms
Enter
Wait+Screen /summary:/
Sleep 700ms
Type "What grew where."
Sleep 300ms
Enter
Wait+Screen /status:/
Sleep 700ms
Type "2"
Sleep 300ms
Enter
Wait+Screen /started:/
Sleep 700ms
Type "soon"
Sleep 300ms
Enter
Wait+Screen /too short\n.*started:/
Sleep 700ms
Type "2026-03-01"
Sleep 300ms
Enter
Wait+Screen /optional\):/
Sleep 700ms
Type "1"
Sleep 300ms
Enter
Wait+Screen /Y.n\)/
Sleep 3s
Type "y"
Enter
Wait+Screen /added garden-log/
Sleep 5s
