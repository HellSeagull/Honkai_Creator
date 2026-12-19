# Releasing

## Make a release

1. Commit everything and make sure the tree is clean (`git status`).
2. Check the build: `.\.venv\Scripts\python tools\check.py`.
3. `.\.venv\Scripts\python tools\make_release.py --version 1.0` writes `dist\Honkai_Studio-1.0.zip` (default version:
   today's date) from **tracked files only** and refuses if a never-ship path (secrets, game art, `.xcf`, user
   settings, caches, `animestudio\work`...) is tracked. `dist\` is git-ignored.
4. On GitHub: Releases > Draft a new release, tag `v1.0`, write short notes, attach the zip, publish.
5. Users unzip it and double-click `Honkai Studio.bat`.

## Suggested repository description

> Honkai Impact 3rd / Honkai: Star Rail video toolkit for Windows: recordings to score card, clips, music, render and YouTube publish in one app, plus card templates, background remover and music videos.

## Suggested topics

`honkai-impact-3rd`, `honkai-star-rail`, `youtube`, `video-editing`, `ffmpeg`, `tkinter`, `python`,
`game-recording`, `thumbnail-generator`, `ocr`, `windows`, `music-video`

These are drafts: set them yourself under the repository's About settings on GitHub. The README screenshots and
banner still need captures that show no game art.
