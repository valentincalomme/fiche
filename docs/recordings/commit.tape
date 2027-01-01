# A commit message that says which records changed
Output site/assets/recordings/commit.gif
Source docs/recordings/shared/settings.tape
Set Height 445

Hide
Type `. docs/recordings/shared/project.sh example`
Enter
Wait
Type `on 2026-03-02`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "sed -i 's/status: active/status: finished/' data/projects/personal.yaml"
Sleep 300ms
Enter
Wait
Sleep 1s

Type `fiche commit -m "The recipe site is done"`
Sleep 300ms
Enter
Wait+Screen /finished\n/
Sleep 4s

Type "git log --oneline"
Sleep 300ms
Enter
Wait+Screen /Start/
Sleep 5s
