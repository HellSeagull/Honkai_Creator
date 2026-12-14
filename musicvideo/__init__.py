"""Music Video mode: a song + a list of videos -> a video cut on the beat, with a circle visualizer around a
logo and the song's lyrics.

  audio.py     beats, bars, loudness and the spectrum of the song (librosa)
  scenes.py    every video studied once: scenes, motion, brightness, sharpness (cached)
  lyrics.py    LRCLIB lookup, .lrc files, pasted lyrics lined up with the vocals
  plan.py      which part of which scene plays on each beat span
  overlay.py   the visualizer, the logo and the lyrics drawn over each frame
  asslyrics.py the animated lyric styles: each word an ASS event moved by the beats, drawn by ffmpeg (libass)
  render.py    decode the planned spans, draw the overlay, encode with the song
  page.py      the mode's pages (Song, Videos, Lyrics, Plan, Look, Render)
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "study" / "cache" / "mv"          # safe to delete: everything in it is found again
STATE = ROOT / "musicvideo.json"                  # the user's projects and look (not shipped)
STYLES = Path(__file__).resolve().parent / "styles.json"   # shipped defaults of the look
