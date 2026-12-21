# Show HN

**Title:** Show HN: Altron – an open-source voice assistant that lives in the MacBook notch

**URL:** https://github.com/Nzxt20/altron

**Text:**

I built Altron for myself and use it every day: you say “Altron, …”, a small pill opens in the notch, and it does the thing — changes a setting, opens or arranges windows, answers a question, finds a file.

Some details:

- Speech recognition runs locally (MLX Whisper). The brain is your choice: a local model through Ollama (qwen3:8b) that works with no internet, or your own Anthropic key (OpenAI optional) for full power.
- Mac control: in our own test of 30 everyday tasks (settings, apps, windows, wallpaper, volume) it completed 28, about 4 s per task. The test and its tasks are in the repo.
- Safety: it asks “yes or no?” out loud before risky steps, and deleting files requires Touch ID. A spoken password is never accepted.
- Memory, notes and logs stay on the Mac, next to the code. No account, no server of ours.
- Russian, Uzbek and English.

Install is one line (`curl … install.sh | bash`), no sudo. macOS 14+, Apple Silicon. MIT.

It is a personal project, so there are rough edges — I'd love feedback on what breaks on your Mac.
