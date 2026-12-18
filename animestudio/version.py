"""Pinned AnimeStudio CLI release (HellSeagull/AnimeStudio fork, win-x64, self-contained).

To bump: set TAG to the new release tag, then copy the hash from the release's
AnimeStudio-CLI-<tag>-win-x64.zip.sha256 asset into SHA256. The next use installs the new
version into bin/<tag>/ (the old folder is left in place and can be removed by hand).
"""

REPO = "HellSeagull/AnimeStudio"
TAG = "v2026.12.17.2"
ZIP_NAME = f"AnimeStudio-CLI-{TAG}-win-x64.zip"
ZIP_URL = f"https://github.com/{REPO}/releases/download/{TAG}/{ZIP_NAME}"
SHA256 = "d8eee7f285dd81d5722e302c5c3705e43b704e63e416ef825f5d31f8133088e0"
EXE_NAME = "AnimeStudio.CLI.exe"
