# Music Video mode

Every step and setting of the Music Video mode. The short version is in the [README](../README.md#-music-video).

## Music Video
A song and some videos become one video: the cuts land on the song's beats, a circle visualizer pulses around your logo, and the
lyrics are shown with the sung word lit. Steps (left bar):
- **Song**: pick a song of the music library (the folder the Music step uses; **Folder…** changes it, **Other file…** takes any
  file). Its tempo, beats, bars and loud parts are found by themselves (about 10 s, then cached).
- **Videos**: **Add videos…** / **Add a folder…**: recordings, compilations, trailers. Each video is studied once (cached): its scenes,
  how lively each moment is, sharpness, colour, and black bars baked into the picture (they are cut off). Dark and flat stretches
  (loading, fades) are never used. The ✕ on a row or **Remove all** takes videos off the list (the files stay where they are);
  the plan is made again once you stop clicking. Scroll the list with the wheel.
- **Lyrics**: looked up on [lrclib.net](https://lrclib.net) by the song's title and length, and saved as a `.lrc` next to the song
  (read from there next time). Not found: paste the lyrics in the box (one line per sung line) and press **Tap along**: the song
  plays and you press **Space** as each line starts (**Esc** stops and keeps the lines tapped so far). **Guess times** spreads the
  lines over the song instead (a rough start). **− / + 0.1 s / 0.5 s** move every line. The **timeline** shows each line as a
  block over the song's loudness and beats: drag its middle to move it, an end to change when it starts or stops (a line never
  runs over the next one); the strip on top is the whole song (press or drag to jump), wheel scrolls, Ctrl + wheel zooms.
  **▶ Play** plays the song from the chosen line (or where you clicked) with a moving playhead; while it plays, **Space** starts
  the chosen line now and chooses the next one. A time or a word can also be edited in the box. Everything is saved to the
  `.lrc` by itself. **No lyrics** marks an instrumental.
- **Plan**: the cuts. Loud parts cut every beat or two, quiet parts every bar (**Pace**: Calm / Normal / Fast). Lively scenes go
  to loud parts, calm ones to quiet parts, the sharpest and most colourful first, never the same moment twice, the videos in turn.
  The top strip is the whole song (click to move the close-up, or use the wheel); the close-up shows each cut's picture, the
  beats and the lyrics. Click a cut: **Swap** (another piece), **Lock** (kept by **Shuffle** and pace changes), **Watch here**
  (a small 12 s preview in your video player).
- **Look**: a still of the result at **Preview at**, redrawn after each change. Under it: **Flash** (on bar starts in loud
  parts), **Punch** (a small zoom on each loud beat) and **Cinema bars** (black bands top and bottom, so the picture is 2.39:1
  like a film, `cinema.aspect` in styles.json; the lyrics then sit in the bottom band, beside the visualizer). **Drag the
  visualizer or the lyrics on the preview** to put them anywhere (they snap to the middle; a click without dragging opens their
  tab). On the right, four tabs:
  - **Visualizer**: place (**Free (drag)**, with **Across** / **Height** sliders, or **Bottom left** / **Bottom right**), shape (**Bars**, **Blocks**, **Dots**, **Wave**),
    colours (**One**; **Gradient**, colour 1 at the bottom to colour 2 at the top; **By level**, quiet bars colour 1 and loud
    ones colour 2; **Rainbow**, turning slowly), size, bar length, number of bars, height (centred only), glow, pulse (on
    beats), shade (a soft dark disc so the bars read on bright scenes), ring. **+** after the swatches picks any colour.
  - **Logo**: **Choose…** any picture (cropped to a circle, inside the visualizer; without one, a plain disc), spin, size,
    **Beat bump** (how much it grows on each beat, more in loud parts) and **Bar kick** (a harder hit on each bar's first beat).
    **Shown From / Until** (with **Here** = the preview's time) and **Fade**: when the visualizer and logo are on screen.
  - **Lyrics**: text colour, sung-word colour, size, place (**Auto**: the bottom cinema bar, else at **Height**; **Free (drag)**:
    anywhere, with **Across** / **Height**); **When**: shown before it is sung, kept after
    it ends, fade. Each line's own times are on the Lyrics page. Impact, no outline (`lyrics.font` / `lyrics.outline`).
    **Motion** (next to **Text**) moves the lyrics with the music: a style (**Plain**: no motion; **Clean**, **Kinetic**,
    **Neon**, **Impact**: `lyric_styles` in styles.json), then **Enter** (Fade; Rise and Zoom, word after word; Sung, each word
    when it is sung), **Word pop** (a word grows as it is sung), **Beat bump**, **Glow** (behind the sung words, stronger in
    loud parts) and **Shake** (a jolt on each bar's first beat, loud parts only). These lyrics are written as an ASS subtitle file
    that ffmpeg draws (libass, in the usual "full" ffmpeg builds); without libass they are drawn plainly.
  - **Video**: 1080p / 1440p / 4K, 30 / 60 fps, quality.
  Double-click a slider to go back to its default.
- **Render**: the name (pre-filled from the song's title), saved in the render folder (Settings › Folders) under
  `Music Video\`; an existing file is never overwritten (`_2`, `_3`…). The GPU encodes when there is one (AV1 on RTX 40+, else
  HEVC). A 4-minute song at 1080p60 takes about 6–7 minutes.

Defaults of the look are in `musicvideo\styles.json` (sizes are fractions of the picture, so any resolution works); your changes
and each song's plan are kept in `musicvideo.json`. Song and video studies are cached in `study\cache\mv\` (safe to delete).
