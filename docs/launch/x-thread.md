# X thread (draft, 6 posts)

1/ Altron 3.0 is out. A voice AI that lives in your Mac's notch — and on Macs without a notch (Mac mini, iMac, external display) it draws one.
Say “Altron, …” — it does it. Open source, MIT.
[demo.gif]

2/ Your Mac by voice: settings, apps, windows, wallpaper, volume.
Our test: 28 of 30 real tasks, ~4 seconds each.

3/ It asks first. “Delete 3 old screenshots? Yes or no?”
And nothing gets deleted without Touch ID.

4/ Your choice of brain:
• offline — local model via Ollama, speech recognized on the Mac
• full power — your own Anthropic or OpenAI key

5/ Memory, notes and logs stay on your Mac. No account. Russian, Uzbek, English.
It updates itself: one notification, you say “yes”, done.

6/ One line to install (macOS 14+, Apple Silicon):
curl -fsSL https://raw.githubusercontent.com/Nzxt20/altron/main/install.sh | bash
github.com/Nzxt20/altron
