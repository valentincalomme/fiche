# One file becomes a file for each record
Output site/assets/recordings/convert.gif
Source docs/recordings/shared/settings.tape
Set Height 525

Hide
Type `. docs/recordings/shared/project.sh example`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "ls data/projects"
Sleep 300ms
Enter
Wait+Screen /personal.yaml/
Sleep 1s

Type "fiche convert projects --into 'projects/{id}.yaml'"
Sleep 300ms
Enter
Wait+Screen /2 records converted/
Sleep 3s

Type "ls data/projects"
Sleep 300ms
Enter
Wait+Screen /photo-sorter.yaml +recipe-site.yaml/
Sleep 1s

Type "cat data/projects/recipe-site.yaml"
Sleep 300ms
Enter
Wait+Screen /  *skills:|skills:/
Sleep 5s
