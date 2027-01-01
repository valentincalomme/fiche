# The files become tables, and answer a question in SQL
Output site/assets/recordings/sqlite.gif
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

Type "fiche sqlite build/cv.db"
Sleep 300ms
Enter
Wait+Screen /build.cv.db: skills/
Sleep 2s

Type `python -m sqlite3 build/cv.db \`
Enter
Type `  "SELECT target, count(*) FROM projects_skills GROUP BY target"`
Sleep 300ms
Enter
Wait+Screen /'python', 2/
Sleep 6s
