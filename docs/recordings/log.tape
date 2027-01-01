# The history of a record with an earlier ID
Output site/assets/recordings/log.gif
Source docs/recordings/shared/settings.tape
Set Height 230

Hide
Type `. docs/recordings/shared/project.sh`
Enter
Wait
# The commits of docs/guides/history.md, with the same dates and so the same hashes
Type `on 2026-03-02 && cp -R "$OLDPWD/tests/usage/guides/history/." . && mkdir data && cp step1/projects.yaml data && fiche commit`
Enter
Wait
Type `on 2026-03-03 && cp step2/projects.yaml data && fiche commit`
Enter
Wait
Type `on 2026-03-05 && fiche rename projects recipe-site family-recipes --yes && fiche commit`
Enter
Wait
Type "clear"
Enter
Wait
Show
Sleep 500ms

Type "fiche log projects family-recipes"
Sleep 300ms
Enter
Wait+Screen /d40ba55.*renamed/
Sleep 7s
