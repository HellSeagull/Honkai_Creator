# Clips, Music, Render and Done: details

The pages after the card, in detail. The short version is in the [README](../README.md#video-maker). YouTube publishing is in the [README](../README.md#-publish-on-youtube-optional).

## Clips step
**Make project** opens the **Clips** page. It shows the video in play order: a bar of the
whole video (each clip as long as it lasts in it), then Intro, Card, Content, Character cards and Outro, each clip with its picture, its
rule and the part kept (bar over the full clip, kept seconds). **Add** (per section), **▲ ▼** to reorder, **✕** to take a clip out of
the project (the file stays), double-click to watch, click a section's title to fold it. Every change is
saved in the project file at once. The ✎ round button opens the preset's **cut rules** in a sheet over the page (name, part, file name, start, end, length, speed,
volume, mute; ▲ ▼ to reorder, ✕, + Add). **Save** checks them and writes rules.json (the hand-written original is kept once as
`rules.json.bak`). On the Music page, ✎ opens the **music rules** (each track's parts: plays during / from / for) and the preset's
music defaults.
**Next: Music** goes to the Music page.

## Music step
At the top, the video bar and under it one lane per part the music plays over (intro+card, content, outro…): each track where it
really plays (as the render does it: in order, "2×" repeats, "fill" shares the time left, Loop starts the music again; a faded part
is a loop, "silent" means the music ends before that part). **Pick…** opens the music picker over the page (your library on the left: search, ▶ to listen, click a track to add it,
Enter adds the first match, **Choose folder…**; the playlist on the right: ▶ ▲ ▼ ✕ and the 1×/2×/3×/4×/fill chip, with a check of
the picked music against the content's length; **Use this playlist** or **Cancel** / Esc), **Add** a file; per track
**▲ ▼ ✕** and the chip that cycles *as the rule says → 2× → 3× → 4× → fill*. The playlist is remembered per preset.
**Auto mix** (yellow, next to Pick…): one click, no sound knowledge needed. It listens to the fights' own sound and to the
music (the parts the video uses), then sets Clip sound and Music volume so the music sits just under the game sound,
turns ducking off (game sound never stops) and levels the whole video for YouTube (−14 LUFS). A few seconds the first
time, cached after; the values stay editable.
On the right, the sound settings (volume, plays during, loop, fades, ducking, loudness): type a value and press Enter, or click a
switch / the ‹ › arrows. Everything is saved in the project at once. **Next: Render** goes to the Render page.
**Loop** only repeats the main music (the part in **Plays during**): a piece a rule puts in another part (the intro / outro
sting) plays once. A piece shorter than its part fades out where it ends (the rest of the part is silent).
**One track per clip** (music that plays during content): the 1st track over the 1st content clip, the 2nd over the 2nd…
(from the first again when there are more clips). At each cut the two tracks crossfade (Fade out seconds, centred on
the cut), so the music never drops to silence between fights; a longer track is faded out there. A shorter track starts
again when Loop is on (crossfaded with itself), else it ends there.

## Render step
The YouTube thumbnail (the one made in the Card step; the card when there is none, e.g. Star Rail), the video's length and the output file (**Change…**, **Open folder**, **Write description**, **Copy tags**); on the right the
video settings (resolution and codec with the ‹ › arrows, fps, quality, fade between clips, how long still pictures last, **Videos fill the frame**: a clip of another shape is scaled up to cover the whole video, its edges cut off evenly, instead of black bars; still pictures are always shown whole). **Render
video** renders in the background (progress bar; the round ✕ cancels), writes the description (.txt) next to the video, then goes to
**Done**.

## Done step (after the render)
Click **Done** in the left bar once the video is rendered in Video Maker. It finds the project of the chosen takes (the one Make
project wrote, or the newest `.vmproj` of the preset that uses them) and its rendered video. Click the picture to watch it.
**It's done · Clean up** asks for confirmation, then does what is ticked:
- **Move the video and its description** to your Videos folder (`finished_folder` in `user_settings.json` to change it), named after the
  YouTube title (first line of the `.txt`; `|` and `:` become `｜` `：`).
- **Takes used in the video**, **Other takes of this run**, and (unticked by default) **Files not recognised**: to the **Recycle Bin**
  with the recorder's `.json`. Nothing is deleted for good.
- Always kept: the card and its description, the `.vmproj`, the preset folders (`Output` included), and the test recordings
  listed in `checks.json` (see [Checking a change](../README.md#checking-a-change)).
- The run's scores go into the Score History (`history.json`); a score above your best on that boss shows **★ New best** in Notices.
- **Make a Short** (next to Publish): a vertical 1080×1920 YouTube Short from the end of the best fight (highest score; with
  cycles, the last fight), up to the results screen: the fight in the middle over a blurred copy of itself, the title on top, the boss
  and its score below. 45 s by default (`"short": {"seconds": 30}` in a preset of `rules.json` to change it, 59 at most). Written as
  `<video>_short.mp4` with a `.txt` (the description, `#Shorts` added to the title); **Publish Short** uploads it like the video, and it
  moves with the video at clean up.
- **One Short per fight** (Memorial Arena, Starward, Anomaly: `"short": {"per_fight": true, "title": "…"}` in the preset): a row under
  Publish with **Make the Shorts**, then each fight's Short (click its name to watch it) and its own round Publish button. Each is
  `<video>_short_<n>.mp4`, titled from the preset's `"title"` (`{boss}` `{score}` `{cycles}` `{n}` `{pair}`, the card name's `{1}`
  `{2}`…, `{version}` `{round}` `{week}`, Memorial Arena's `{rank}` `{short}` = the card's rank and short boss name; a ` | ` part whose value is missing is left out; `#Shorts` added), and described like the video
  without its timecodes. `{boss}` is the boss's full title as the game writes it when the reading matched one of the Library's
  `"titles"` (e.g. "The Giver, Master of Legions, Lance of Fury"), else the card's name for that fight, else "Fight n" (never raw
  OCR text).
- **Edit a Short and make it again** (one Short per fight): the round ✎ next to a made Short opens a sheet with its **Name on the
  Short**, **Score** (the yellow pill), **Title** and **Description** (keep the Short's own `.txt`, only its title changed, or write it
  again from the video's description), all pre-filled. A new name also changes the title, unless you edited the title yourself.
  **Remake** makes just that Short again in the background (progress on the Shorts row): from its take, or, when the take is gone
  (or you pick **Cut from: The finished video**), from the finished video itself at that fight's chapter times (the cut between two
  clips is found exactly). The new file is written first, then the old Short and its `.txt` go to the **Recycle Bin**. The edits are
  kept in `<video>.shorts.json` (moved with the video at clean up) and used by later remakes, labels and Make the Shorts. A Short
  that is already on YouTube is never uploaded again: the YouTube copy keeps the old version (replace it in YouTube Studio); the
  local file is still made again.
- **No run in the recordings folder** (takes cleaned up or moved): Done shows the last render (**Past render** in the ribbon) and its
  Shorts, found from the video's chapters, so they can still be edited and made again. Clean up stays off for it.
- SUPERSTRING: **Label the fight in Study first** opens the Phase Study page on the chosen take, to add it to the phase library
  before the take goes to the Recycle Bin. The ← button in its side bar comes back here; if you saved the phases, the description is
  rewritten with them.
