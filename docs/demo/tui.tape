# From the repo root: python3 -I docs/demo/render.py
# The helper supplies the local API, the demo config, and the output path.
Require cdnscli

Set Shell "bash"
Set Theme "Catppuccin Mocha"
Set FontFamily "DejaVu Sans Mono, Menlo, monospace"
Set FontSize 18
# Leave room for the full records shortcut bar, including [q] Quit.
Set Width 1400
Set Height 440
Set Padding 20
Set Margin 14
Set MarginFill "#15151f"
Set BorderRadius 12
Set WindowBar Colorful
Set WindowBarSize 34
Set Framerate 20
Set TypingSpeed 80ms

# Launch the TUI and choose example.net.
Sleep 500ms
Type "cdnscli"
Sleep 400ms
Enter
# Hold on the three loaded zones after the startup spinner.
Sleep 2600ms
Down
Sleep 650ms
Enter
Sleep 1800ms

# Open the record editor and update the IPv4 address.
Down
Sleep 500ms
Type "e"
Sleep 1500ms
Up
Enter
Sleep 600ms
Backspace 1
Type "5"
Sleep 800ms
Enter
Sleep 650ms
Ctrl+S
Sleep 2200ms

# Return to the zone list before the animation loops.
Escape
Sleep 1200ms
