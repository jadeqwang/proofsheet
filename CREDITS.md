# Credits

Code in this repository is MIT (see `LICENSE`). Third-party assets keep their own licences:

- **render/**: every prop, texture, body, font and vendored library is listed in [`render/layout/assets/CREDITS.md`](render/layout/assets/CREDITS.md) (CC-BY 4.0 items need that attribution kept).

## Everything outside render/ and hard-shots/

### Fonts (all SIL Open Font License 1.1; licence texts in `shorts/fonts/licences/` unless noted)

| Path | Font | Copyright holder | Source | Licence file |
|---|---|---|---|---|
| shorts/fonts/Anton_normal_400.ttf | Anton | The Anton Project Authors | https://github.com/googlefonts/AntonFont | licences/OFL-anton.txt |
| shorts/fonts/Archivo-VF.ttf | Archivo | The Archivo Project Authors (Omnibus-Type) | https://github.com/Omnibus-Type/Archivo | licences/OFL-archivo.txt |
| shorts/fonts/BigShouldersDisplay-VF.ttf | Big Shoulders Display | The Big Shoulders Project Authors (Xotype) | https://github.com/xotypeco/big_shoulders | licences/OFL-bigshouldersdisplay.txt |
| shorts/fonts/CormorantGaramond-VF.ttf, CormorantGaramond-Italic-VF.ttf | Cormorant Garamond | The Cormorant Project Authors | https://github.com/CatharsisFonts/Cormorant | licences/OFL_Cormorant.txt |
| shorts/fonts/IBMPlexMono-Bold.ttf, IBMPlexMono-Medium.ttf | IBM Plex Mono | IBM Corp. | https://github.com/IBM/plex | licences/OFL-ibmplexmono.txt, OFL_IBMPlexMono.txt |
| shorts/fonts/IMFeENrm28P.ttf, IMFeENit28P.ttf | IM FELL English (Roman, Italic) | Igino Marini | https://iginomarini.com / https://github.com/googlefonts/imfell | licences/OFL-imfellenglish.txt |
| shorts/fonts/InstrumentSerif_*.ttf | Instrument Serif | The Instrument Serif Project Authors | https://github.com/Instrument/instrument-serif | licences/OFL-instrumentserif.txt |
| shorts/fonts/JetBrainsMono_normal_400.ttf, _800.ttf | JetBrains Mono | The JetBrains Mono Project Authors | https://github.com/JetBrains/JetBrainsMono | licences/OFL-jetbrainsmono.txt, LICENSE-jetbrains-mono.txt |
| shorts/fonts/MaShanZheng-Regular.ttf | Ma Shan Zheng | The Ma Shan Zheng Project Authors | https://github.com/googlefonts/mashanzheng | shorts/fonts/OFL_MaShanZheng.txt |
| shorts/fonts/NotoSerifDisplay-VF.ttf | Noto Serif Display | Google Inc. | https://github.com/notofonts/latin-greek-cyrillic | licences/OFL-notoserifdisplay.txt |
| shorts/fonts/NotoSerifSC-VF.ttf | Noto Serif SC | Adobe (Source Han Serif), Google Noto | https://github.com/notofonts/noto-cjk | licences/OFL-notoserifsc.txt (added) |
| shorts/fonts/Oswald_normal_700.ttf | Oswald | The Oswald Project Authors | https://github.com/googlefonts/OswaldFont | licences/OFL-oswald.txt (added) |
| shorts/fonts/Overpass-wght.ttf | Overpass | The Overpass Project Authors (Red Hat) | https://github.com/RedHatOfficial/Overpass | licences/OFL-overpass.txt |
| shorts/fonts/PressStart2P-Regular.ttf | Press Start 2P | The Press Start 2P Project Authors (CodeMan38) | https://github.com/codeman38/PressStart2P | licences/OFL-pressstart2p.txt |
| shorts/fonts/ReenieBeanie.ttf | Reenie Beanie | James Grieshaber (Typeco) | https://github.com/googlefonts/reeniebeanie | licences/OFL-reeniebeanie.txt |
| shorts/fonts/SpaceMono-Regular.ttf, -Bold.ttf | Space Mono | The Space Mono Project Authors (Colophon) | https://github.com/googlefonts/spacemono | licences/OFL-spacemono.txt |
| shorts/fonts/Unbounded-VF.ttf | Unbounded | The Unbounded Project Authors (NaN) | https://github.com/googlefonts/unbounded | licences/OFL-unbounded.txt |
| karaoke/film-v6/fonts/EBGaramondKaraoke-Medium.ttf, -MediumItalic.ttf | EB Garamond (renamed derivative "EB Garamond Karaoke") | The EB Garamond Project Authors | https://github.com/octaviopardo/EBGaramond12 | karaoke/film-v6/fonts/OFL.txt |


### Models / data

| Path | Name | Author | Licence | Source |
|---|---|---|---|---|
| qa/lipsync/rare-earth/lbpcascade_animeface.xml | lbpcascade_animeface (OpenCV LBP cascade for anime faces) | nagadomi | MIT (Copyright 2011 nagadomi@nurs.or.jp; header embedded in the XML; text in LICENSE-lbpcascade_animeface.txt, added) | https://github.com/nagadomi/lbpcascade_animeface |

### Web resources referenced at runtime (not vendored)

- Google Fonts CSS (Big Shoulders Display, IBM Plex Mono, IBM Plex Sans, Newsreader), all OFL 1.1, linked from review-pages HTML.
- hls.js 1.5.20 (Apache-2.0, https://github.com/video-dev/hls.js) loaded from cdnjs in one HTML page.

### npm dependencies (package.json)

| Package | Version | Licence | Source |
|---|---|---|---|
| three | 0.170.0 | MIT | https://github.com/mrdoob/three.js |
| @dimforge/rapier3d-compat | 0.21.0 | Apache-2.0 | https://github.com/dimforge/rapier |
| playwright, playwright-core | 1.56.1 | Apache-2.0 | https://github.com/microsoft/playwright |

## hard-shots/

| Path | Name | Author | Licence | Source |
|---|---|---|---|---|
| hard-shots/models/hand_landmarker.task | MediaPipe HandLandmarker (float16) | Google | Apache-2.0 | https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker |
| (downloaded at first run by handsearch) | CLIP ViT-L-14 via open_clip; DINOv2-base | OpenAI; Meta | MIT; Apache-2.0 | Hugging Face hub |
| hard-shots/tools/handsearch/examples/picks_example.json | ids of free-licence photos (Openverse / Wikimedia Commons; CC0 / CC-BY) | their photographers | per photo, recorded by gather.py | not redistributed: ids only |
