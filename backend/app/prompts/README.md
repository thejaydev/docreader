# Prompts

What the Ollama model is told. Edit the wording here and restart the backend.

| File | Used for |
|---|---|
| `veda_system_prompt.md` | Veda's instructions for answering from the project's sources |
| `small_talk_system.md` | Replying to greetings and thanks, without searching the documents |
| `chat_title_system.md` | Naming a chat after its first question |

Every file here is a fixed instruction. Never put document text or user input in them: the sources
and the question are added by `question_with_sources` in `app/services/prompts.py`.
