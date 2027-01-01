# How all recordings look. Each one sets its own height, so that no output scrolls away.
Set Shell "bash"
Set FontFamily "JetBrains Mono"
Set FontSize 18
Set LetterSpacing 0
Set LineHeight 1.2
Set Width 960
Set Padding 28
# The navy, cream, yellow and orange of the logo, and a green and blue that fit with them
Set Theme { "name": "fiche", "background": "#01172d", "foreground": "#fbf3eb", "cursor": "#fbb70d", "selection": "#1d3a57", "black": "#01172d", "red": "#ff7b5c", "green": "#8fd18a", "yellow": "#fbb70d", "blue": "#6cb6f5", "magenta": "#f06702", "cyan": "#79d0d6", "white": "#fbf3eb", "brightBlack": "#6b8299", "brightRed": "#ff9a80", "brightGreen": "#aee3a9", "brightYellow": "#ffd35c", "brightBlue": "#9bcdf9", "brightMagenta": "#ff8f3d", "brightCyan": "#a5e3e7", "brightWhite": "#ffffff" }
Set Framerate 12
Set TypingSpeed 45ms
Set CursorBlink false
# The prompt from project.sh. A command that takes longer, or prints something else than the script
# waits for, stops the recording with an error.
Set WaitPattern /^\$ ?$/
Set WaitTimeout 10s
