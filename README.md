# AAA Local Studio

Private, on-demand picture jobs on Jason's PC: short titles, storyboard pages, silent test cuts and picture-only
edit lists for DaVinci Resolve. It runs only from its installed folder on that PC. Nothing is uploaded or posted.

- `studio.py` does the jobs with the local Craft programs and FFmpeg.
- `Phone/bridge.py` offers them as tools; `Phone/studio_client.py` calls one tool and exits.
- `resolve_cli.py` reads whether Resolve is open and prepares edit lists. It never changes a Resolve project.

**On hold:** everything that needs the GPU, the demo, and Director storyboards and performances. Those tools answer
"not available" and start nothing.

## What a finished result means

- The record names the exact clips it was made from (name and SHA-256) and the SHA-256 of each video or picture made.
- If a clip is swapped while a job is running, the job fails and nothing is registered.
- If a finished video is changed or removed later, it is no longer passed on to other jobs, and `studio_result` says
  which file changed. Project files are there to be edited, so editing one doesn't matter.
- Results made before December 20, 2026 have no SHA-256 on record. They still work and are checked by size.

## Tests

```
python -m unittest discover -s tests -t .
```

They need Pillow and nothing else. A pretend PC in a temporary folder stands in for the real one and small text files
stand in for videos: no program, GPU or media is touched. They don't show that the real programs still work with it.
