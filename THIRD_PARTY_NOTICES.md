# Third-party notices

Honkai Studio's own code is under the MIT licence (see [LICENSE](LICENSE)). It includes, uses or downloads the
following third-party things.

## Shipped in this repository

### lbpcascade_animeface (nagadomi), MIT

`Template_Generator/tools/animeface/lbpcascade_animeface.xml` is the anime face detector cascade by nagadomi
(http://anime.udp.jp/data/lbpcascade_animeface.xml, https://github.com/nagadomi/lbpcascade_animeface), read by
`Template_Generator/facecrop.py`. Its licence text is also at the top of the XML file:

```
The MIT License (MIT)

Copyright (C) 2011 by nagadomi@nurs.or.jp

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

## Downloaded at use, not shipped

- **AnimeStudio CLI** (fork at https://github.com/HellSeagull/AnimeStudio): downloaded by `animestudio/install.py`
  on first use of Library > From game, checked against a pinned SHA-256, kept in `animestudio/bin/` (not committed).
  See that repository for its licence and those of its own dependencies.
- **Real-ESRGAN** (optional upscaler, `Template_Generator/tools/realesrgan/`, not committed): see
  https://github.com/xinntao/Real-ESRGAN for its licence.
- **Background removal models** used by rembg (downloaded to `BG_Remover/models/`, not committed): see the
  rembg project and each model's own licence.

## Python libraries installed by `Honkai Studio.bat`

numpy, Pillow, imageio-ffmpeg, winrt (winrt-runtime and the winrt-Windows.* projections), google-api-python-client,
google-auth-oauthlib, google-auth-httplib2, opencv-python-headless, onnxruntime-directml, rembg, tkinterdnd2,
librosa. The Recorder (separate program) also uses PyAudioWPatch and pystray. They are installed from PyPI, not
shipped here: see each project's licence. FFmpeg comes with imageio-ffmpeg (see its licence information).

## Game content

Honkai Impact 3rd and Honkai: Star Rail, their names, characters and artwork are trademarks and property of their
owners (HoYoverse / Cognosphere). This project is a fan-made tool and is not affiliated with or endorsed by
HoYoverse. The repository ships no game art. Pictures extracted with Library > From game come from your own game
install and stay on your computer (they are git-ignored); do not redistribute them.
