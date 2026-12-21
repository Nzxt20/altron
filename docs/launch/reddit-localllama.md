# r/LocalLLaMA

**Title:** Altron: a macOS voice assistant that keeps working offline (MLX Whisper + Ollama qwen3:8b), MIT

Built this as my daily driver on a MacBook. The offline story, honestly:

- **Ears are local:** MLX Whisper — base for the wake word, small for each phrase, large‑v3‑turbo as a fallback; ~2 GB downloaded once.
- **Local brain:** Ollama `qwen3:8b` (~5.7 GB). When there's no internet Altron answers and handles simple commands through it. On a 16 GB Mac it's fine; on 8 GB I'd skip the local brain.
- **Local voice without keys:** Piper (~60 MB), plus Qwen3‑TTS on 16 GB+ Macs.
- **Cloud is optional:** with your own Anthropic key (OpenAI optional) you get the best answers and Mac control. Keys stay in `config/`, never committed.
- Memory, notes, logs: plain files on your Mac.

Mac control numbers are from our own 30‑task test with the cloud brain (28/30, ~4 s) — I haven't benchmarked Mac control on qwen3:8b alone yet, so no claims there.

Repo (MIT): https://github.com/Nzxt20/altron — curious which small local models you'd try for tool calling on 16 GB.
