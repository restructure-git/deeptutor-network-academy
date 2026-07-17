# DeepTutor v1.5.1 patches (multi-language bug fix)

`pip install deeptutor` gives you a clean copy of these files. On a fresh
install (e.g. a new laptop), overwrite them with the versions in this folder
to restore Japanese (or any non-en/zh) language support for Book generation.

## The bug

`deeptutor.services.config.loader.parse_language()` only recognized `en`/
`zh` and silently collapsed every other language code (including `ja`) to
`"zh"`. Two places call it:

- `agents/question/pipeline.py` (quiz generation) — caused every quiz block
  in a Japanese book to come out in Chinese.
- `services/prompt/manager.py` (`PromptManager.load_prompts`) — caused the
  visualize pipeline (Book figure/interactive blocks) to load Chinese prompt
  templates regardless of the requested language.

Separately, `agents/visualize/agents/analysis_agent.py` and
`code_generator_agent.py` never appended a language directive to their
system prompt at all, so the figure `description` field stayed in whatever
language the loaded template happened to be in.

## The fix

- `services/config/loader.py`: `parse_language()` now passes through any
  explicitly-requested language code (e.g. `"ja"`) instead of collapsing it
  to `"zh"`. Empty/`None` input still defaults to `"zh"` (unchanged).
- `agents/visualize/agents/analysis_agent.py` and `code_generator_agent.py`:
  both now call `append_language_directive(system_prompt, self.language)`
  (from `deeptutor.services.prompt.language`) before the LLM call, matching
  the pattern already used by `book/agents/ideation_agent.py`.

Verified (2026-07-17): regenerating a quiz block and a figure block for the
"ja" language book produced fully Japanese output after this patch.

## How to reapply after a fresh `pip install deeptutor==1.5.1`

```bash
DEST=.venv/Lib/site-packages/deeptutor   # adjust to your venv path
cp patches/deeptutor-1.5.1/services/config/loader.py "$DEST/services/config/loader.py"
cp patches/deeptutor-1.5.1/agents/visualize/agents/analysis_agent.py "$DEST/agents/visualize/agents/analysis_agent.py"
cp patches/deeptutor-1.5.1/agents/visualize/agents/code_generator_agent.py "$DEST/agents/visualize/agents/code_generator_agent.py"
```

Restart `deeptutor start` afterward so the new process picks up the change.
