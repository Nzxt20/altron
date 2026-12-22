# r/macapps

**Title:** I made a free, open-source voice assistant that lives in the notch (Altron 3.0)

Say “Altron, turn on dark mode” or “Altron, change my wallpaper” — a pill opens in the notch, shows it's listening, works, and says “Done”.

What it does today:
- System Settings, apps and windows by voice — 28 of 30 tasks in our own test, ~4 s each
- Asks “yes or no?” before risky steps; deleting files needs Touch ID
- Mini chat in the menu bar, if you'd rather type
- No notch? On a Mac mini, iMac or external display it draws a virtual one
- Updates itself (asks first)
- Notes, reminders, mail, calendar, web search
- Russian, Uzbek, English

Speech recognition runs on your Mac. Brain: local (Ollama) or your own Anthropic/OpenAI key.

Free, MIT, macOS 14+ on Apple Silicon. One-line install:
`curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash`

GitHub: https://github.com/Nzxt20/altron — demo GIF in the README. Feedback very welcome.
