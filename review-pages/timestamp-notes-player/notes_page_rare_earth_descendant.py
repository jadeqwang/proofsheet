#!/usr/bin/env python3
"""Build the local review page for a cut: timestamped notes, a lip-sync check per sung shot, and the open decisions.

  python3 -I pipeline/review/notes_page.py [--name cut4]

Modelled on chaosmonkey-video's tools/review/notes_page.py. Writes review/<name>_notes.html, review/stills/*.jpg (cut from
out/rare_earth_alt_pop_yt.mp4 and the unused takes) and review/sync_test.mp4 (a flash and a beep once a second, to see
whether this browser plays sound and picture together). Everything is local: the page plays the films from out/ and
keeps what is typed in the browser's localStorage. Edit DECISIONS and LIPS below for the next cut.
"""
import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
YT = ROOT / "out/rare_earth_alt_pop_yt.mp4"
TAKES = ROOT / "pipeline/reshoot/takes"

LINKS = [("docs/factcheck/FABLE.md", "fact-check: Fable"), ("docs/factcheck/CODEX.md", "fact-check: Codex"),
         ("HANDOFF.md", "handoff notes")]

# the eight sung shots that were re-shot against the alt-pop vocal: (id, shot in timeline.js, words, start, end)
LIPS = [
    ("yearning", "You're yearning to see the life out there", 5.80, 9.91),
    ("listen", "Are you still there", 11.77, 13.68),
    ("caught", "I think I've (caught)", 24.83, 26.25),
    ("blink", "The beating blinking of (a star)", 27.05, 29.61),
    ("transit_eye", "(it's) not that (far)", 33.05, 34.98),
    ("keep_yagi", "(Keep) looking", 66.21, 67.33),
    ("care2", "Do you still care (weakest of the eight by measurement)", 80.00, 82.33),
    ("listen2", "Are you still there (second time)", 88.16, 89.98),
]
LIP_OPTS = ["In sync", "Mouth is early", "Mouth is late", "Wrong mouth shapes: re-roll", "Can't tell"]

# still = (source, seconds, caption); source "yt" = the film, otherwise a file in pipeline/reshoot/takes
DECISIONS = [
    dict(id="synctest", title="0. First: is this browser in sync?",
         why="Choose 'Sync test' in the Video menu above the player and play it. A white flash and a beep happen once a second. If they are not "
             "together here, judge lip sync frame by frame instead (keys , and .): the word being sung at the current frame is highlighted under "
             "the player, taken from the vocal's own timings, so it does not depend on how the browser plays sound.",
         opts=["Flash and beep are together", "The beep is late", "The beep is early", "Didn't check"], free=True),
    dict(id="dance", title="1. The dance at 2:42 to 2:48 (STILL HERE)",
         why="New take. The hip-sway walk is gone: she bounces with her feet planted, pumps a fist, then the jump, the squat and the antenna raised "
             "and held, as in the remix. The dance cuts at 2:29 to 2:34 are unchanged.",
         stills=[("yt", 163.0, "2:43.0 bounce"), ("yt", 164.4, "2:44.4 fist"), ("yt", 165.2, "2:45.2 jump"), ("yt", 165.9, "2:45.9 squat"),
                 ("yt", 167.2, "2:47.2 antenna up")],
         opts=["Right", "Better, but still not how I move (say what)", "Go back to the old take from the jump onwards, hold still before it"], free=True),
    dict(id="gmt", title="2. Giant Magellan Telescope tag at 1:17",
         why="The tag says UNDER CONSTRUCTION, which is the project's own phrase. Both fact-checkers found that all seven mirrors are cast and three "
             "finished, but work on the mountain has been paused since 2024 and there is no NSF construction award yet (final design review mid-2027). "
             "The caption under the drawing now reads 'SEVEN 8.4 m MIRRORS, ALL CAST / "
             "PLANNED OPERATIONS: 2030s'.",
         stills=[("yt", 79.0, "1:19 the roster")],
         opts=["Keep UNDER CONSTRUCTION", "COMPONENTS UNDER CONSTRUCTION", "MIRRORS CAST · IN FINAL DESIGN", "Other (say)"], free=True),
    dict(id="acen", title="3. Alpha Centauri's distance at 1:35",
         why="On screen: 4.37 LY, the familiar figure (2016 astrometry). The newest dedicated measurement (2021) gives 4.34. Proxima, 4.25, is "
             "printed separately as the nearest star.",
         stills=[("yt", 94.6, "1:34.6")],
         opts=["Keep 4.37", "Change to 4.34", "Print ABOUT 4.3"], free=True),
    dict(id="words", title="4. The reworded captions at 1:30 to 1:51",
         why="Changed where both fact-checkers agreed: ARRIVES 2243 (was a running year labelled as the arrival); '1936 · BBC TELEVISION SERVICE "
             "BEGINS' (was 'first regular VHF television'; Berlin was 1935); 'AN SKA-CLASS ARRAY could detect...' (was 'our own receivers'; the "
             "paper assumes the finished SKA); 'ARECIBO-CLASS RADAR'; 'DETECTABLE LEAKAGE IS NOT' (was 'a detectable signal is not'). Not changed, "
             "tick any you want: ",
         stills=[("yt", 91.5, "1:31.5"), ("yt", 95.0, "1:35"), ("yt", 104.5, "1:44.5"), ("yt", 107.0, "1:47 about 90 light-years"), ("yt", 110.0, "1:50")],
         multi=True,
         opts=["All fine as it now reads", "Hobby-Eberly: '10 m' should say '10 m EFFECTIVE'", "'STARS PASSED' should say 'CATALOGUE STARS PASSED'",
               "Add '~' before every arrival year on the star labels", "SKA tag: 'BUILDING + COMMISSIONING' instead of 'UNDER CONSTRUCTION'",
               "Something reads wrong (say)"], free=True),
    dict(id="v5", title="5. Verse 5 (2:06 to 2:27): should DOT sing on screen?",
         why="Verse 5 is all data and lettering now; DOT is not in it. Four close-ups of her singing these lines were shot today (two takes each) "
             "and are not in the film. Frames from them below. Putting them in means a small inset, kept in the top half for the live layout.",
         stills=[("rn_v5a_paleblue__332ae98b9b.mp4", 3.6, "'Lived my life on a pale blue dot'"), ("rn_v5b_signal__28f89cb259.mp4", 2.5, "'Your signal here'"),
                 ("rn_v5c_star__42c8eab32d.mp4", 3.0, "'The beating blinking of a star'"), ("rn_v5d_own_alone__3fa4620967.mp4", 4.5, "'How could we be alone'"),
                 ("yt", 131.0, "verse 5 as it is now, 2:11")],
         opts=["Yes, put her in as an inset", "Yes, but full frame for some lines (say which)", "No, leave verse 5 as it is"], free=True),
    dict(id="lift", title="6. The dishes catch it (2:02 to 2:06): the low camera",
         why="From last night's pass: this shot got a new low camera in both layouts.",
         stills=[("yt", 123.0, "2:03"), ("yt", 125.5, "2:05.5")], opts=["Keep the low camera", "Go back to the higher view", "Say what"], free=True),
    dict(id="barnard", title="7. Barnard's Star label",
         why="From last night's pass: the Barnard's Star label was dropped from the first bar of the wavefront scene (1:33) to make room.",
         stills=[("yt", 94.0, "1:34")], opts=["Fine without it", "Put it back"], free=True),
    dict(id="mcd", title="8. Sutro Tower or McDonald Observatory",
         why="The reused remix shots stand DOT on Sutro Tower in San Francisco. For the live audience a McDonald Observatory shot could stand "
             "alongside or replace it. It would be a new generated environment plate.",
         stills=[("yt", 7.5, "0:07.5"), ("yt", 28.3, "0:28.3")],
         opts=["Keep Sutro only", "Add a McDonald shot alongside", "Replace Sutro with McDonald where possible"], free=True),
    dict(id="ideas", title="9. Ideas not started: tick the ones you want",
         why="Each is a separate piece of work.", multi=True,
         opts=["Opening sky over the venue with the ecliptic (needs the show date)", "Exoplanet census in discovery order during the build (0:42 to 0:57)",
               "Print borders as a riso plate that drops out in verse 3", "Contact-graph nodes of several shapes ('kinds of minds') in the final",
               "The hand re-mouthing pass on the new takes (mouth shapes drawn to each syllable)", "Fix the invented lettering on DOT's jacket in the new takes"],
         free=True),
    dict(id="next", title="10. What next", why="This is the fourth cut.", opts=["Another pass with these notes", "Close enough: move to finishing"], free=True),
]

# ---------------------------------------------------------------------------------------------------------------------
# cut 5 (session 4). Decision extras: vids = [(file under review/, caption)] small players; toggle = [(label, file under
# review/)] one player switched between versions at the same time; glob = (dir under ROOT, pattern) images copied into
# review/<name>_assets/ at build time, so a rebuild picks up whatever is there.
LINKS5 = [("docs/session4/ONSCREEN_FACTS.md", "every fact on screen (sheet for the astronomer)"), ("docs/session4/DANCE_THINKING.md", "outro: the reasoning"),
          ("docs/session4/MCDONALD_AUDIT.md", "McDonald: audit and sources"), ("review/cut4_answers.md", "your cut-4 answers"), ("HANDOFF.md", "handoff notes")]

CHANGES5 = [
    (37.5, "Pale blue dot label (0:35): now 'EARTH · 0.12 PIXEL IN VOYAGER'S CAMERA'. The figure is from JPL's own caption (Photojournal PIA00452)."),
    (79.0, "Giant Magellan Telescope tag (1:17): 'COMPONENTS UNDER CONSTRUCTION'."),
    (94.6, "Alpha Centauri (1:35): 4.34 LY."),
    (94.0, "Barnard's Star is back (1:34): 'BARNARD'S STAR · 5.96 LY · 1942'. The live layout only has room for two labels at once, so it now shows "
           "Alpha Centauri and Barnard's, then Procyon, then Altair, and drops Sirius and Wolf 359 (the YouTube layout keeps all of them). See decision 6."),
    (42.6, "Exoplanet census across the build (0:42 to 0:57): every confirmed planet in order of discovery, a year and running total, a histogram by "
           "method. Kepler's 2014 and 2016 batches land on drum hits; the total, 6,473, lands at 0:56."),
    (66.2, "The stretched picture at 1:06 and 1:28 is fixed. Those two takes came back in portrait and were being stretched to landscape."),
    (5.8, "All eight sung shots have new timing, set by reading each take frame by frame against the vocal (see the lip-sync list below)."),
    (80.0, "'Do you still care' (1:20): not re-rolled. All three takes sing the line in 1.6 s where you take 2.3 s, so a re-roll would rush again. "
           "Instead the best take is stretched so each mouth shape sits on its word."),
    (88.2, "'Are you still there', second time (1:28): a different take. The old one kept her mouth shut through the first three words."),
    (162.2, "Outro (2:42 to 2:48): the dance is replaced by one deliberate action. See decision 1."),
    (0.0, "McDonald Observatory replaces Sutro Tower in the opening shot (0:00), the pull-back (0:13), the globe zoom (0:15), the blink wave "
          "(2:31) and the HUD text. The three sung shots in verse 1 still show Sutro. See decisions 3 to 5."),
    (126.2, "Verse 5 (2:06 to 2:27): DOT now sings in an inset. Decision 2 plays it both ways."),
]

# (id, words, start, end, what changed)
LIPS5 = [
    ("yearning", "You're yearning to see the life out there", 5.80, 9.91, "You said: very slightly early. Mouth moved 1 frame later."),
    ("listen", "Are you still there", 11.77, 13.68,
     "You said: late. Our frame-by-frame reading said the opposite (the old timing looked most of a syllable early), so the mouth was moved 11 frames "
     "LATER, against your verdict. This is the one to check on the nudge page first."),
    ("caught", "I think I've (caught)", 24.83, 26.25, "You said: moderately early. Mouth moved 2 frames later."),
    ("blink", "The beating blinking of (a star)", 27.05, 29.61, "You said: slightly early. Mouth moved 1 to 2 frames later."),
    ("transit_eye", "(it's) not that (far)", 33.05, 34.98, "You said: late. Mouth moved 2 frames earlier."),
    ("keep_yagi", "(Keep) looking", 66.21, 67.33, "Stretch fixed. Her face only shows for the last 0.7 s; mouth moved 3 frames later."),
    ("care2", "Do you still care", 80.00, 82.33, "You said: wrong mouth shapes. Different take, stretched so each shape sits on its word."),
    ("listen2", "Are you still there (second time)", 88.16, 89.98, "You said: very early and distorted. New take, landscape, sings all four words."),
]
LIP_INTRO5 = ("Same controls as last time. New this time: a separate page where you set the timing yourself. Each shot plays against the vocal with "
              "a one-frame earlier / later button; when it looks right, press 'Copy all offsets' there and paste that text to Claude along with this page's.")

DECISIONS5 = [
    DECISIONS[0],
    dict(id="outro", title="1. Outro, 2:42 to 2:48 (STILL HERE): which action?",
         why="These six seconds are not a groove: the band stops dead at 2:42.2 and one distorted guitar rings out, swelling to a peak at 2:44.8, with a "
             "piano note at 2:46.0. So the idea is one deliberate gesture per musical event, eyes on the sky, the hand-built antenna raised like a torch: "
             "her answer to Echo's beacon. IN THE CUT NOW: 'Answer' (the first clip), because it has no dance at all and its timing lands on the swell and "
             "the piano note. The 'held chord' clips keep the jump and squat you liked, but in the better one her jacket seems to vanish in the last pose. "
             "Each clip has the song under it from 2:40.",
         vids=[("dance/rs18b_answer__7cb2d6ad67.mp4", "A. Answer (in the cut). She listens, hand on her headphone, face up; hand flat on her chest on the swell; raises the antenna slowly on the piano note and holds."),
               ("dance/rs18c_heldchord__fd80764ca4.mp4", "B. Held chord. Two seconds still, then the jump on the swell, the low squat, antenna straight up on the piano note, frozen."),
               ("dance/rs18c_heldchord__52cd217a77.mp4", "C. Held chord, second take. The same, but she holds the antenna level, like a barbell."),
               ("dance/rs18d_bookend__9952fdd862.mp4", "D. Bookend. She turns her back as in the opening shot, raises the antenna to the sky, glances back. Her hair covers the dot on the jacket."),
               ("dance/rs18d_bookend__a512f08e91.mp4", "E. Bookend, second take. The same with the antenna raised on a diagonal."),
               ("dance/rs18_stillhere__41ce478967.mp4", "F. The cut-4 take (bounce, fist, jump, squat, antenna), for comparison.")],
         opts=["A. Answer", "B. Held chord", "C. Held chord, second take", "D. Bookend", "E. Bookend, second take", "F. Go back to the cut-4 take",
               "None of these (say what the idea should be)"], free=True),
    dict(id="v5", title="2. Verse 5 (2:06 to 2:27): with DOT or without?",
         why="The same verse both ways. Switch while it plays; it keeps its place. With DOT, some captions are shortened and one live lyric line sets "
             "smaller to make room. Known gap: no take covers 'is not that' (2:19.4 to 2:20.9), so the inset fades out there and returns on 'far'. "
             "The full film in the main player has DOT in.",
         toggle=[("With DOT · YouTube", "v5/v5_with_dot_yt.mp4"), ("Without · YouTube", "v5/v5_without_dot_yt.mp4"),
                 ("With DOT · live", "v5/v5_with_dot_live.mp4"), ("Without · live", "v5/v5_without_dot_live.mp4")],
         multi=True,
         opts=["Keep DOT in", "Leave DOT out", "Keep her in, and shoot one more take to cover 'is not that'", "Keep her in, the gap is fine",
               "The inset should be different (say how)"], free=True),
    dict(id="mcd_look", title="3. McDonald Observatory: is the look right?",
         why="Each picture is the old Sutro frame on the left and the new McDonald frame on the right. DOT stands on the catwalk of the Harlan J. Smith "
             "dome on Mt Locke, facing the Hobby-Eberly Telescope on Mt Fowlkes, 1.28 km away. Positions come from a 3D model of the site built from map "
             "data, so the shots agree with each other. These are from the second pass (painted sky, ridges, HET on the far ridge). The three sung shots keep their takes; only the background "
             "behind her was replaced. Known flaws: the pull-back's aerial half is plainer than the Sutro one; a thin dark bar shows beside her hair "
             "for the last 0.3 s of 'yearning' (about 0:09.6); the HET's alignment tower is drawn as a thin mast, not the white cylinder.",
         glob=("out/review/cut5_mcdonald", "pair_*.jpg"),
         opts=["Good", "Right place, but too plain next to the remix: another round", "Go back to Sutro for these shots", "Say what"], free=True),
    dict(id="mcd_hud", title="4. McDonald: the HUD text",
         why="Top left of the opening shot, where it used to say 'SUTRO / SF'.",
         opts=["'McDONALD OBS / TX' is fine", "'McDONALD OBSERVATORY'", "'MT LOCKE / TX'", "Other (say)"], free=True),
    dict(id="mcd_sung", title="5. McDonald: the three sung shots in verse 1",
         why="'Yearning', 'listen' and 'blink' (about 8.6 s in all) still have Sutro's masts and city fog behind her, so verse 1 currently goes "
             "McDonald, Sutro, Sutro, McDonald. They were not re-shot because their lip sync is under review. Cutting her out and putting the McDonald "
             "background behind her keeps every mouth frame; re-shooting resets the lip-sync verdicts.",
         stills=[("yt", 7.5, "0:07.5 yearning"), ("yt", 12.5, "0:12.5 listen"), ("yt", 28.3, "0:28.3 blink")],
         opts=["Replace the background behind her (keep the takes)", "Re-shoot the three once lip sync is settled", "Leave them on Sutro"], free=True),
    dict(id="barnard_live", title="6. Barnard's Star in the live layout",
         why="Live now shows Alpha Centauri and Barnard's Star, then Procyon, then Altair. Sirius and Wolf 359 are dropped from live only.",
         stills=[("yt", 94.0, "1:34 (YouTube layout)")],
         opts=["That trade is right", "Keep Sirius, drop Procyon or Altair instead (say which)", "Fit them all in, smaller", "Say what"], free=True),
    dict(id="census", title="7. The exoplanet census (0:42 to 0:57)",
         why="Watch it in both layouts. 1996 to 2013 goes by in under a second (the histogram carries it); from 2017 it is one year every two beats. "
             "The Kepler batch labels (+784 in 2014, +1,276 in 2016) are the archive's Kepler-discovered planets for those years, not the 715 and 1,284 "
             "quoted in the validation papers.",
         stills=[("yt", 43.7, "0:43.7"), ("yt", 45.1, "0:45.1"), ("yt", 49.4, "0:49.4"), ("yt", 56.2, "0:56.2")],
         opts=["Good", "Too busy over the Echo shots: keep it in the first four seconds only", "Good, but change something (say)"], free=True),
    dict(id="proof", title="8. The astronomer's proofread",
         why="Yes, it makes sense, and a credit on the end card is right. The sheet for them is docs/session4/ONSCREEN_FACTS.md (link at the top of "
             "this page): every factual string by timestamp with its source. Type their name as it should be credited when you have one.",
         opts=["I'll send them the sheet as it is", "Make it a nicer page or PDF first", "Not yet"], free=True),
    dict(id="flags", title="9. Small inconsistencies the sheet turned up: tick what to change",
         why="Any of these can also wait for the astronomer.", multi=True,
         opts=["Wasat: print '61 LY' in both places (verse 5 has 61, the wavefront has ABOUT 60; catalogue 60.7)", "Wasat: print 'ABOUT 60 LY' in both places",
               "Voyager's distance: '6 BILLION KM' in both places (0:19 has 6.1 × 10⁹ km, 0:35 has 6 BILLION KM)",
               "Kepler batches: use the validation papers' 715 and 1,284 instead of the archive's 784 and 1,276",
               "Hobby-Eberly: '10 m EFFECTIVE' instead of '10 m'",
               "'MORE THAN ONE LIGHT-DAY' for Voyager 1: recheck against the show date before the final render", "Leave them all for the astronomer"],
         free=True),
    dict(id="next", title="10. What next", why="This is the fifth cut.", opts=["Another pass with these notes", "Close enough: move to finishing"], free=True),
]

# ---------------------------------------------------------------------------------------------------------------------
# cut 6 (session 5). Her cut-5 answers: review/cut5_answers.md.
LINKS6 = [("review/astronomer/index.html", "the astronomer's proofreading page"), ("review/cut5_answers.md", "your cut-5 answers"),
          ("docs/session5/LOG_lip.md", "lip sync: what moved"), ("HANDOFF.md", "handoff notes")]

CHANGES6 = [
    (24.83, "'I think I've caught' (0:24): you said very slightly late. Mouth moved 1 frame earlier."),
    (27.05, "'The beating blinking of a star' (0:27): you said slightly early. Mouth moved 1 frame later."),
    (80.0, "'Do you still care' (1:20): 'do you' now arrives 3 frames sooner; 'still care' is exactly where it was."),
    (88.16, "'Are you still there', second time (1:28): 'there' opens 1.5 frames sooner; the first three words are untouched."),
    (9.6, "The thin dark bars beside her hair at the end of 'yearning' (0:09.6) are gone."),
    (93.7, "Stage layout, 1:33 to 1:38: all six nearby stars are labelled (Alpha Centauri, Barnard's Star, Wolf 359, Sirius, Procyon, Altair), "
           "slightly smaller, each in a fixed place around the Sun with a line to its star. Switch the player to the live layout to see it. "
           "The YouTube layout is unchanged."),
]

LIPS6 = [
    ("yearning", "You're yearning to see the life out there", 5.80, 9.91, "You said: in sync. Not touched."),
    ("listen", "Are you still there", 11.77, 13.68, "You said: in sync. Not touched."),
    ("caught", "I think I've (caught)", 24.83, 26.25, "You said: very slightly late. Mouth moved 1 frame earlier."),
    ("blink", "The beating blinking of (a star)", 27.05, 29.61, "You said: slightly early. Mouth moved 1 frame later."),
    ("transit_eye", "(it's) not that (far)", 33.05, 34.98, "You said: in sync. Not touched."),
    ("keep_yagi", "(Keep) looking", 66.21, 67.33, "You said: in sync. Not touched."),
    ("care2", "Do you still care", 80.00, 82.33, "You said: 'do you' late, 'still care' in sync. 'Do you' moved 3 frames earlier, easing to no change by 'still'."),
    ("listen2", "Are you still there (second time)", 88.16, 89.98, "You said: 'there' slightly late. 'There' moved 1.5 frames earlier; the rest unchanged."),
]
LIP_INTRO6 = ("Same controls as last time. Four shots moved (caught, blink, care2, listen2); the four you called in sync were left alone. The nudge "
              "page was not rebuilt, so it still shows the cut-5 timing: see decision 3.")

DECISIONS6 = [
    DECISIONS[0],
    dict(id="stars_live", title="1. Stage layout: all six nearby stars (1:33 to 1:38)",
         why="You asked to fit them all in, smaller. Type went from 36/30 px to 34/28 px; up to five labels are on screen at once, and each is at "
             "full strength for at least 1.7 s. The red dashes in these pictures mark the area above the performers; they are not in the film.",
         glob=("out/review/cut6/page", "Stage layout*.jpg"),
         opts=["Good", "Too crowded: stagger them more", "Too small to read from the back: fewer, larger", "Say what"], free=True),
    dict(id="astro", title="2. The astronomer's page",
         why="It is at review/astronomer/index.html (link at the top of this page). It has the film, timestamped notes, one row per fact on "
             "screen with a still and a Correct / Needs a change / Not sure choice, the open questions in a sidebar, and how they want to be "
             "credited. They press 'Copy everything' and paste the text back to you. There is also a single-file copy, "
             "review/astronomer/rare_earth_proofread.html, that can go as an attachment or on a shared drive.",
         opts=["Ready to send", "Publish it as a private link I can share from claude.ai", "Change something first (say what)"], multi=True, free=True),
    dict(id="nudge", title="3. Your lag-nudge offsets",
         why="Your paste said the offsets were copied separately, and they did not arrive. This cut uses your verdicts only, one frame at a time. "
             "If you still have the text from 'Copy all offsets', paste it with this page's; it will be applied on top of the cut-5 timing it was "
             "measured against.",
         opts=["Pasting them with this", "I did not set any: the verdicts were the whole answer"], free=True),
    dict(id="v5gap", title="4. Verse 5: the gap on 'is not that' (2:19.4 to 2:20.9)",
         why="You kept DOT in. No take covers these three words, so the inset fades out there and comes back on 'far'..",
         opts=["The gap is fine", "Shoot one more take to cover it"], free=True),
    dict(id="next", title="5. What next", why="This is the sixth cut. Not yet done: the lettering fix on DOT's jacket in the new takes; the hand "
         "re-mouthing pass; the ideas not started (opening sky over the venue, riso borders in verse 3, 'kinds of minds' nodes in the final).",
         multi=True,
         opts=["Another pass with these notes", "Close enough: move to finishing", "Fix the jacket lettering", "Do the hand re-mouthing pass"], free=True),
]

# ---------------------------------------------------------------------------------------------------------------------
# cut 7 (session 6). Her cut-6 answers: review/cut6_answers.md.
LINKS7 = [("review/astronomer/index.html", "the astronomer's proofreading page"), ("review/cut6_answers.md", "your cut-6 answers"),
          ("docs/session6/LOG_lip.md", "lip sync: what moved"), ("docs/session6/LOG_audio.md", "the k in Keep: what was done"),
          ("analysis/ffff/keep_k/F5_clip63.5-67.5.wav", "Keep, before (4 s of audio)"),
          ("analysis/ffff/keep_k/F6a_clip63.5-67.5.wav", "Keep, after (in this cut)"),
          ("analysis/ffff/keep_k/F6b_clip63.5-67.5.wav", "Keep, a softer k (not in this cut)"), ("HANDOFF.md", "handoff notes")]

CHANGES7 = [
    (65.2, "'Keep' (1:05.7): a k is back. Nothing had been cut from the word itself: this 'Keep' never had a k burst of its own, and the "
           "'fuh' before it supplied the stop. The k of the next 'keep' (1:07.3) is laid in at 1:05.712; 38 ms of audio changed and no timing moved. "
           "It was built from measurements and has not been heard by anyone: see decision 1."),
    (24.83, "'I think I've caught' (0:24): 'I think' is untouched. 'I've' opens 4 frames sooner, so the 'caught' mouth lands just before the cut "
            "instead of 'I've' sitting on it."),
    (126.2, "Verse 5, 'pale blue' (2:06): lips re-drawn on 7 drawings so they shut on the m of 'my' and open through it; whole shot 1.5 frames sooner."),
    (133.31, "Verse 5, 'beating blinking ... planet's' (2:13): 7 drawings re-mouthed so the b, b and p closures land on their consonants. You had not "
             "flagged this one; the old take is kept if you prefer it."),
    (140.85, "Verse 5, 'far from my own' (2:21): the mouth was closing during the held 'far', which is what read as early. 18 drawings re-mouthed: "
             "'far' stays open, the held 'my' is a small open mouth, 'own' opens on time."),
]

LIPS7 = [
    ("caught", "I think I've (caught)", 24.83, 26.25, "You said: 'think' in sync, 'caught' slightly late. 'I've' moved 4 frames earlier; 'I think' unchanged."),
    ("v5_1", "my pale blue (dot)", 126.2, 129.54, "You said: very late. Re-mouthed by hand (7 drawings), plus 1.5 frames sooner."),
    ("v5_3", "beating blinking of a star ... planet's transit", 133.31, 139.27, "Not flagged by you. Three lip closures re-mouthed onto their consonants."),
    ("v5_4", "far from my own", 140.85, 147.02, "You said: slightly early at 2:21.77. 'Far' now stays open; 'my' and 'own' re-mouthed."),
]
LIP_INTRO7 = ("Only the shots that changed are listed. The seven you called in sync were not touched. The second verse-5 shot ('I think I've "
              "caught', 2:10) was examined and left: its timing is right, but every open mouth is the same small shape, and only a new take "
              "would change that.")

DECISIONS7 = [
    DECISIONS[0],
    dict(id="keep_k", title="1. The k in 'Keep' (1:05.7)",
         why="Listen in the film from about 1:04, or to the three 4-second clips linked at the top (before, after, softer). The softer one is "
             "the burst alone at -3 dB.",
         opts=["Good: sounds like 'Keep'", "Too much k: use the softer one", "Still too weak", "Sounds like a tick or a 't', not a k", "I'll redo it in Suno"],
         free=True),
    dict(id="v5b", title="2. Verse 5, second shot: 'I think I've caught' (2:10 to 2:13)",
         why="In time, but the mouth shapes are generic. Re-mouthing cannot fix that because it borrows mouths from the same take.",
         opts=["Fine as it is", "Shoot a new take"], free=True),
    dict(id="next", title="3. What next", why="This is the seventh cut. Not yet done: the lettering fix on DOT's jacket in the new takes; the ideas "
         "not started (opening sky over the venue, riso borders in verse 3, 'kinds of minds' nodes in the final). The astronomer's page has been "
         "rebuilt with this cut's film and is ready for you to send.",
         multi=True, opts=["Another pass with these notes", "Close enough: move to finishing", "Fix the jacket lettering"], free=True),
]

# ---------------------------------------------------------------------------------------------------------------------
# cut 8 (session 7). Her cut-7 answers: review/cut7_answers.md.
LINKS8 = [("review/cut7_answers.md", "your cut-7 answers"),
          ("docs/session7/LOG_lip.md", "lip sync: what moved"), ("docs/session7/LOG_audio.md", "the k in Keep: what was done"),
          ("analysis/ffff/keep_k/clips/F5_63.5-68.5.wav", "Keep, no k (5 s of audio)"),
          ("analysis/ffff/keep_k/clips/F6_63.5-68.5.wav", "Keep, cut 7's k (you said: still too weak)"),
          ("analysis/ffff/keep_k/clips/F7_63.5-68.5.wav", "Keep, in this cut"),
          ("analysis/ffff/keep_k/clips/F7b_63.5-68.5.wav", "Keep, 3 dB stronger still (not in this cut)"),
          ("review/astronomer/index.html", "the astronomer's proofreading page"), ("HANDOFF.md", "handoff notes")]

CHANGES8 = [
    (65.2, "'Keep' (1:05.7): a longer, louder k. Cut 7's k was as loud as a natural one but half as long: 44 ms from burst to vowel, against "
           "86 ms in the 'keep' at 1:07.3. Now the whole k of that 'keep' is laid in (burst and breath, 3 dB up), with the short silence that "
           "precedes a k restored before it. 134 ms of audio differ from the approved master; the vowel has not moved. Built from "
           "measurements; nobody has heard it: see decision 1."),
    (126.2, "Verse 5, 'my pale blue dot' (2:06): you were right, it was a whole syllable early. The take had been lined up with its 'blue' "
            "mouth on the sung 'pale'. Moved 10.5 frames later; last cut's redrawn mouths were removed, since on the right syllables the "
            "take's own mouths fit."),
    (140.85, "Verse 5, 'far from my own' (2:21): the take sings faster than you do, so by the end its 'How' mouth sat on 'own'. Each mouth is "
             "now pinned to its own sound (the take is slowed or sped up between them); last cut's redrawn mouths were removed. One thing to "
             "watch: a short closed-eye smile at 2:24.6, in the rest after 'own', now passes quickly."),
]

LIPS8 = [
    ("v5_1", "my pale blue (dot)", 126.2, 129.54, "You said: early by a whole syllable. Moved 10.5 frames later."),
    ("v5_4", "far from my own", 140.85, 147.02, "You said: early. Every mouth pinned to its sound."),
]
LIP_INTRO8 = ("Only the two shots that changed are listed. Everything you called in sync, and the second verse-5 shot, were not touched.")

DECISIONS8 = [
    DECISIONS[0],
    dict(id="keep_k2", title="1. The k in 'Keep' (1:05.7)",
         why="Listen in the film from about 1:04, or to the 5-second clips linked at the top (no k, cut 7's k, this cut's, and a stronger one).",
         opts=["Good: sounds like 'Keep'", "Still too weak: use the stronger one", "Too much k", "Sounds like a tick or a 't', not a k",
               "I'll redo it in Suno"], free=True),
    dict(id="own_word", title="2. The word OWN on screen (2:23)",
         why="While fixing the mouth we found the lyric timing file has 'own' a second late: you start singing it at about 2:23.2, the file "
             "says 2:24.2, and the on-screen word follows the file. It has been this way in every cut. Look at 2:22 to 2:25.",
         opts=["Move the word to where it is sung", "Leave it"], free=True),
    dict(id="next", title="3. What next", why="This is the eighth cut. Not yet done: the lettering fix on DOT's jacket in the new takes; the ideas "
         "not started (opening sky over the venue, riso borders in verse 3, 'kinds of minds' nodes in the final).",
         multi=True, opts=["Another pass with these notes", "Close enough: move to finishing", "Fix the jacket lettering"], free=True),
]

# ---------------------------------------------------------------------------------------------------------------------
# cut 9 (session 8). Her cut-8 answers: review/cut8_answers.md.
LINKS9 = [("review/cut8_answers.md", "your cut-8 answers"),
          ("review/keep_f8.html", "Keep: all the candidates to listen to (A, A2, B, B2 and references)"),
          ("analysis/ffff/keep_k/clips_f8/ref_natural_keep_the_faith_66.9-68.6.wav", "'keep the faith' alone (the source word)"),
          ("analysis/ffff/keep_k/clips_f8/B_replace_tuned_62-70.wav", "Keep, in this cut (B, 8 s of audio)"),
          ("docs/session8/LOG_audio.md", "the Keep: what was done"), ("docs/session8/LOG_lettering.md", "jacket patch: what was done"),
          ("review/stills/jacket/README.md", "where the jacket lettering is, shot by shot"),
          ("review/astronomer/index.html", "the astronomer's proofreading page"), ("HANDOFF.md", "handoff notes")]

CHANGES9 = [
    (65.2, "'Keep' (1:05.7): as you asked, the 'keep' of 'keep the faith' is copied onto the first 'Keep'. That word is a short pickup a "
           "whole tone lower (90 ms against 445 ms), so it could not be laid over as it is without the two notes beating. In this cut the "
           "start of your first 'Keep' is replaced by the k and the first moment of the vowel from 'keep the faith', re-pitched to your "
           "note, and your held note takes over after 65 ms. 200 ms of audio differ from the approved master. Built from measurements; "
           "nobody has heard it: see decision 1. Other versions, including a plain overlay, are on the Keep page linked above."),
    (5.8, "DOT's sleeve patch, 'You're yearning' (0:05.8 to 0:07.4): the second line read 'MItE'. It now reads 1420 / MHz."),
    (11.77, "DOT's sleeve patch, 'Are you still there' (0:11.8 to 0:13.7): it read '1A20 / MHE'. It now reads 1420 / MHz; the M is a "
            "little rough if you zoom in, because the patch is about 75 px wide."),
]

LIPS9 = [
    ("yearning", "You're yearning to see the life out there", 5.80, 9.91, "You said: in sync. Timing untouched; only the patch lettering was redrawn."),
    ("listen", "Are you still there", 11.77, 13.68, "You said: in sync. Timing untouched; only the patch lettering was redrawn."),
]
LIP_INTRO9 = ("No mouth was moved in this cut. These two shots are listed only because their takes were re-made for the jacket lettering: "
              "the timing should be exactly as before. Skip this section unless something looks off.")

DECISIONS9 = [
    DECISIONS[0],
    dict(id="keep_k3", title="1. The 'Keep' at 1:05.7",
         why="Listen in the film from about 1:04. This cut has version B from the Keep page (review/keep_f8.html, linked at the top), "
             "which also has A (your overlay, as sung), A2 (overlay, tuned to your note) and B2 (B, louder).",
         opts=["Good", "Still not a k", "Prefer another clip from keep_f8.html (say which)"], free=True),
    dict(id="jacket_patch", title="2. The jacket patch (0:05.8 to 0:07.4 and 0:11.8 to 0:13.7)",
         why="You asked where the lettering was: it is the round patch on DOT's sleeve, in these two shots. The pictures show cut 8 above "
             "and this cut below, enlarged. One more shot has a flaw: at 1:28.2 to 1:30.0 the patch reads correctly for 0.4 s, then smears "
             "into dots as the arm turns. It was left as it is.",
         stills=[("yt", 6.5, "0:06.5 in this cut"), ("yt", 12.5, "0:12.5 in this cut")],
         glob=("review/stills/jacket/fixed", "cut9_patch_before_after_*.png"),
         opts=["Good", "Still looks wrong", "Also fix listen2 at 1:28"], multi=True, free=True),
    dict(id="next9", title="3. What next", why="This is the ninth cut. You said to move to finishing. Ideas never started: opening sky "
         "over the venue (needs the show date), riso borders in verse 3, 'kinds of minds' nodes in the final.",
         multi=True, opts=["Another pass with these notes", "Close enough: move to finishing", "Do one of the ideas first (say which)"], free=True),
]

CUTS = {
    "cut4": dict(links=LINKS, lips=[l + ("",) for l in LIPS], decisions=DECISIONS, changes=[], nudge=None, reshot_tag=" · NEW TAKE of DOT (21 Nov)",
                 lip_intro="These eight shots were re-shot against this vocal today. \"Play\" plays the shot once from half a second before it; \"loop slow\" "
                           "repeats it at half speed. If sound and picture are not together in this browser (decision 0), step through with , and . and "
                           "compare her mouth with the yellow word."),
    "cut5": dict(links=LINKS5, lips=LIPS5, decisions=DECISIONS5, changes=CHANGES5, nudge="lagnudge.html", reshot_tag=" · DOT take changed or re-timed in cut 5",
                 lip_intro=LIP_INTRO5),
    "cut6": dict(links=LINKS6, lips=LIPS6, decisions=DECISIONS6, changes=CHANGES6, nudge=None, reshot_tag=" · DOT take (re-timed where noted)",
                 lip_intro=LIP_INTRO6),
    "cut7": dict(links=LINKS7, lips=LIPS7, decisions=DECISIONS7, changes=CHANGES7, nudge=None, reshot_tag=" · DOT re-timed or re-mouthed in cut 7",
                 lip_intro=LIP_INTRO7),
    "cut8": dict(links=LINKS8, lips=LIPS8, decisions=DECISIONS8, changes=CHANGES8, nudge=None, reshot_tag=" · DOT re-timed in cut 8",
                 lip_intro=LIP_INTRO8),
    "cut9": dict(links=LINKS9, lips=LIPS9, decisions=DECISIONS9, changes=CHANGES9, nudge=None, reshot_tag=" · jacket lettering fixed in cut 9",
                 lip_intro=LIP_INTRO9),
}

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Rare Earth alt-pop __NAME__: notes</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root { color-scheme: dark; --bg:#0d0f14; --panel:#171a22; --line:#343a48; --ink:#ece7da; --dim:#a4a9b8; --acc:#ff5a2a; --mint:#3fd9c0; --yel:#ffd84d; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.45 system-ui,sans-serif; }
  main { max-width:1640px; margin:0 auto; padding:16px; display:grid; grid-template-columns:minmax(0,1.5fr) minmax(360px,1fr); gap:18px; }
  @media (max-width:1050px){ main{ grid-template-columns:1fr; } }
  h1 { font-size:19px; margin:0 0 4px; } h2 { font-size:16px; margin:22px 0 8px; } h3 { font-size:14px; margin:0 0 6px; }
  p { margin:6px 0; color:var(--dim); }
  video { width:100%; background:#000; border-radius:6px; display:block; }
  .bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:8px 0; }
  button, select, textarea { font:inherit; color:inherit; background:var(--panel); border:1px solid var(--line); border-radius:6px; padding:7px 11px; }
  button { cursor:pointer; } button:hover { border-color:var(--acc); } button.primary { background:var(--acc); border-color:var(--acc); color:#160c08; font-weight:600; }
  textarea { width:100%; }
  #pos { font:600 15px ui-monospace,monospace; }
  #lyric { color:var(--dim); min-height:1.6em; font-size:19px; }
  #lyric b { color:var(--yel); }
  #desc { font-size:13px; min-height:1.5em; }
  .note { display:grid; grid-template-columns:190px 1fr 30px; gap:8px; align-items:start; padding:6px 0; border-top:1px solid var(--line); }
  .note a, .jump { color:var(--acc); cursor:pointer; font:13px ui-monospace,monospace; text-decoration:none; }
  .note textarea { min-height:38px; resize:vertical; }
  .note button { padding:3px 8px; }
  .dec { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px 14px; margin:10px 0; }
  .dec label { display:block; margin:4px 0; cursor:pointer; }
  .dec textarea { min-height:36px; margin-top:6px; resize:vertical; }
  kbd { background:#222632; border:1px solid var(--line); border-radius:4px; padding:0 5px; font:12px ui-monospace,monospace; }
  #out { min-height:160px; font:12px ui-monospace,monospace; }
  .side { max-height:calc(100vh - 32px); overflow:auto; position:sticky; top:16px; }
  @media (max-width:1050px){ .side{ position:static; max-height:none; } }
  .imgs { display:grid; grid-template-columns:repeat(auto-fill,minmax(150px,1fr)); gap:8px; margin:8px 0; }
  .imgs figure { margin:0; } .imgs img { width:100%; border-radius:4px; display:block; }
  figcaption { font-size:12px; color:var(--dim); margin-bottom:3px; }
  .lip { display:grid; grid-template-columns:minmax(200px,1fr) minmax(260px,1.4fr); gap:6px 14px; padding:10px 0; border-top:1px solid var(--line); }
  @media (max-width:800px){ .lip{ grid-template-columns:1fr; } }
  .lip label { display:inline-block; margin:2px 12px 2px 0; cursor:pointer; }
  .lip .w { color:var(--ink); }
  #links a { color:var(--acc); }
  .imgs.wide { grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); }
  .vids { display:grid; grid-template-columns:repeat(auto-fill,minmax(200px,1fr)); gap:10px; margin:8px 0; }
  .vids figure { margin:0; } .vids video, .tog video { border-radius:4px; }
  .tog .bar button.on { background:var(--mint); border-color:var(--mint); color:#06201c; font-weight:600; }
  #changes ul { margin:6px 0; padding-left:20px; } #changes li { margin:5px 0; color:var(--dim); }
  .nudge { display:block; background:var(--mint); color:#06201c; font-weight:700; padding:12px 16px; border-radius:8px; text-decoration:none; margin:10px 0; }
  .lip .chg { font-size:13px; color:var(--dim); margin-top:3px; }
</style>
</head>
<body>
<main>
<section>
  <h1>Rare Earth (alt-pop), __NAME__: timestamped notes</h1>
  <p>Everything you type is kept in this browser and survives a reload. When you are done, press <b>Copy everything</b> in the right column and paste it to Claude, or download it as a file.</p>
  <div class="bar" id="links"></div>
  <div class="bar">
    <span>Video</span>
    <select id="src">__SOURCES__</select>
    <select id="rate"><option value="1">1x</option><option value="0.5">0.5x</option><option value="0.25">0.25x</option></select>
  </div>
  <video id="v" controls playsinline></video>
  <div class="bar"><span id="pos"></span></div>
  <div id="lyric"></div>
  <p id="desc"></p>
  <div class="bar">
    <button class="primary" id="add">Add note here (N)</button>
    <button id="ps">shot -</button><button id="b5">-5 s</button><button id="b1">-1 s</button><button id="pf">frame -</button>
    <button id="nf">frame +</button><button id="f1">+1 s</button><button id="f5">+5 s</button><button id="ns">shot +</button>
  </div>
  <p>Keys (when not typing): <kbd>N</kbd> add a note at the current time, <kbd>space</kbd> play or pause, <kbd>&larr;</kbd> <kbd>&rarr;</kbd> one second, <kbd>,</kbd> <kbd>.</kbd> one frame, <kbd>[</kbd> <kbd>]</kbd> previous or next shot, <kbd>Esc</kbd> leave a text box. The yellow word under the player is the word being sung at this exact frame.</p>

  <h2>Notes <span id="count" style="color:var(--dim);font-weight:400"></span></h2>
  <div id="notes"></div>

  <div id="changes"></div>

  <h2>Lip sync, shot by shot</h2>
  <p id="lipintro"></p>
  <div id="nudge"></div>
  <div id="lips"></div>
</section>

<section class="side">
  <h2 style="margin-top:0">Decisions Claude needs from you</h2>
  <div id="decisions"></div>
  <h2>Send it back</h2>
  <div class="bar"><button class="primary" id="copy">Copy everything</button><button id="dl">Download as a file</button><button id="clear">Clear all (asks first)</button></div>
  <textarea id="out" readonly></textarea>
</section>
</main>

<script>
const D = __DATA__;
const FPS = 24, KEY = 'rare_earth_alt_pop___NAME___review';
let S = JSON.parse(localStorage.getItem(KEY) || '{}');
S.notes = S.notes || []; S.dec = S.dec || {}; S.lip = S.lip || {};
const $ = id => document.getElementById(id);
const v = $('v'), src = $('src');
const save = () => { localStorage.setItem(KEY, JSON.stringify(S)); out(); };
const film = () => !/sync_test/.test(src.value);
function fmt(t){ const m=Math.floor(t/60), s=t-m*60; return m+':'+(s<10?'0':'')+s.toFixed(2); }
function shotAt(t){ let r=D.shots[0]; for(const s of D.shots) if(t>=s.in-1e-4) r=s; return r; }
function esc(s){ return s.replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
function lyricAt(t){ const ls=D.lines.filter(l=>t>=l.t-0.3 && t<=l.end+0.3); if(!ls.length) return '';
  return ls.map(l=>l.words.map(w=> (t>=w.t-1e-3 && t<w.end) ? '<b>'+esc(w.w)+'</b>' : esc(w.w)).join(' ')).join('  /  '); }
function label(t){ const s=shotAt(t); return fmt(t)+'  '+s.id+'  '+s.sec; }
let lastShot='', loop=null;
function tick(){ const t=v.currentTime||0;
  if(film()){ const s=shotAt(t);
    $('pos').textContent = fmt(t)+'   frame '+Math.floor(t*FPS+1e-3)+'   shot '+s.id+'   '+s.sec;
    $('lyric').innerHTML = lyricAt(t);
    if(s.id!==lastShot){ lastShot=s.id; $('desc').textContent = s.id+': '+s.desc; }
    if(loop && !v.paused && t>=loop[1]){ if(loop[2]) v.currentTime=loop[0]; else { v.pause(); loop=null; } }
  } else { $('pos').textContent = fmt(t)+'   sync test: the flash and the beep should be together'; $('lyric').textContent=''; $('desc').textContent=''; lastShot=''; }
  requestAnimationFrame(tick); }
function load(){ const t=v.currentTime||0; const keep=film(); v.src=src.value; v.playbackRate=+$('rate').value;
  v.addEventListener('loadedmetadata',()=>{ if(keep && t>0 && t<v.duration) v.currentTime=t; },{once:true}); }
src.onchange=()=>{ loop=null; load(); }; $('rate').onchange=e=>v.playbackRate=+e.target.value;
const seek=d=>{ loop=null; v.currentTime=Math.max(0,v.currentTime+d); };
const frame=d=>{ loop=null; v.pause(); v.currentTime=Math.max(0,(Math.round(v.currentTime*FPS)+d+0.5)/FPS); };
function shotStep(d){ loop=null; const t=v.currentTime, i=D.shots.indexOf(shotAt(t));
  let j = d<0 ? (t-D.shots[i].in>0.5 ? i : i-1) : i+1; j=Math.max(0,Math.min(D.shots.length-1,j)); v.currentTime=D.shots[j].in+0.5/FPS; }
function toFilm(){ if(!film()){ src.selectedIndex=0; load(); } }
function jump(t){ loop=null; toFilm(); v.currentTime=t; v.pause(); v.scrollIntoView({behavior:'smooth',block:'start'}); }
function playRange(a,b,slow){ toFilm(); loop=[Math.max(0,a-0.5), b+0.3, slow]; v.playbackRate = slow ? 0.5 : 1; $('rate').value = slow ? '0.5' : '1';
  const go=()=>{ v.currentTime=loop[0]; v.play(); }; if(v.readyState>=1) go(); else v.addEventListener('loadedmetadata',go,{once:true});
  v.scrollIntoView({behavior:'smooth',block:'start'}); }
$('b5').onclick=()=>seek(-5); $('b1').onclick=()=>seek(-1); $('f1').onclick=()=>seek(1); $('f5').onclick=()=>seek(5);
$('pf').onclick=()=>frame(-1); $('nf').onclick=()=>frame(1); $('ps').onclick=()=>shotStep(-1); $('ns').onclick=()=>shotStep(1);

function addNote(){ if(!film()) return; v.pause(); const n={t:+v.currentTime.toFixed(2), text:''}; S.notes.push(n); S.notes.sort((a,b)=>a.t-b.t); save(); renderNotes(S.notes.indexOf(n)); }
$('add').onclick=addNote;
function renderNotes(focus){ const box=$('notes'); box.innerHTML=''; $('count').textContent=S.notes.length?'('+S.notes.length+')':'';
  S.notes.forEach((n,i)=>{ const row=document.createElement('div'); row.className='note';
    const a=document.createElement('a'); a.textContent=label(n.t); a.title='jump to this time'; a.onclick=()=>jump(n.t);
    const ta=document.createElement('textarea'); ta.value=n.text; ta.placeholder='what you see, what you want'; ta.oninput=()=>{ n.text=ta.value; save(); };
    const x=document.createElement('button'); x.textContent='x'; x.title='delete this note'; x.onclick=()=>{ S.notes.splice(i,1); save(); renderNotes(); };
    row.append(a,ta,x); box.append(row); if(i===focus) ta.focus(); }); }

function choice(el, name, multi, opts, st){ opts.forEach((o,i)=>{ const l=document.createElement('label'); const r=document.createElement('input'); r.type=multi?'checkbox':'radio'; r.name=name;
    if(!multi){ r.checked=st.pick===i; r.onchange=()=>{ st.pick=i; save(); }; }
    else { st.picks=st.picks||[]; r.checked=st.picks.includes(i); r.onchange=()=>{ st.picks=st.picks.filter(k=>k!==i); if(r.checked) st.picks.push(i); st.picks.sort(); save(); }; }
    l.append(r,' '+o); el.append(l); }); }
function box(st, ph){ const ta=document.createElement('textarea'); ta.placeholder=ph; ta.value=st.text||''; ta.oninput=()=>{ st.text=ta.value; save(); }; return ta; }
function fig(path, cap, t){ const f=document.createElement('figure'); const a=document.createElement('a'); a.href=path; a.target='_blank';
  const im=document.createElement('img'); im.src=path; im.loading='lazy'; a.append(im); const c=document.createElement('figcaption');
  if(t!=null){ const j=document.createElement('a'); j.className='jump'; j.textContent=cap; j.title='show in the video'; j.onclick=()=>jump(t); c.append(j); } else c.textContent=cap;
  f.append(c,a); return f; }
function renderDec(){ const b=$('decisions'); b.innerHTML='';
  D.decisions.forEach(d=>{ const st=S.dec[d.id]||(S.dec[d.id]={pick:null,picks:[],text:''}); const el=document.createElement('div'); el.className='dec';
    const h=document.createElement('h3'); h.textContent=d.title; const p=document.createElement('p'); p.textContent=d.why; el.append(h,p);
    if(d.imgs&&d.imgs.length){ const g=document.createElement('div'); g.className='imgs'; d.imgs.forEach(([path,cap,t])=>g.append(fig(path,cap,t))); el.append(g); }
    if(d.wide&&d.wide.length){ const g=document.createElement('div'); g.className='imgs wide'; d.wide.forEach(([path,cap])=>g.append(fig(path,cap,null))); el.append(g); }
    if(d.vids&&d.vids.length){ const g=document.createElement('div'); g.className='vids'; d.vids.forEach(([path,cap])=>{ const f=document.createElement('figure');
        const m=document.createElement('video'); m.src=path; m.controls=true; m.preload='metadata'; m.playsInline=true; m.className='clip';
        const c=document.createElement('figcaption'); c.textContent=cap; f.append(m,c); g.append(f); }); el.append(g); }
    if(d.toggle&&d.toggle.length){ const g=document.createElement('div'); g.className='tog'; const m=document.createElement('video'); m.controls=true; m.preload='metadata'; m.playsInline=true; m.className='clip';
        const bar=document.createElement('div'); bar.className='bar'; const bs=[];
        d.toggle.forEach(([lab,path],i)=>{ const bt=document.createElement('button'); bt.textContent=lab; bs.push(bt);
          bt.onclick=()=>{ const t=m.currentTime||0, playing=!m.paused; bs.forEach(x=>x.classList.remove('on')); bt.classList.add('on'); m.src=path;
            m.addEventListener('loadedmetadata',()=>{ m.currentTime=Math.min(t,m.duration||t); if(playing) m.play(); },{once:true}); }; bar.append(bt); });
        m.src=d.toggle[0][1]; bs[0].classList.add('on'); g.append(bar,m); el.append(g); }
    choice(el,'dec_'+d.id,!!d.multi,d.opts,st); el.append(box(st,'anything to add (optional)')); b.append(el); }); }
function renderLips(){ const b=$('lips'); b.innerHTML='';
  D.lips.forEach(L=>{ const st=S.lip[L.id]||(S.lip[L.id]={pick:null,text:''}); const row=document.createElement('div'); row.className='lip';
    const a=document.createElement('div'); const j=document.createElement('a'); j.className='jump'; j.textContent=fmt(L.a)+' to '+fmt(L.b)+'  '+L.id; j.onclick=()=>jump(L.a); a.append(j);
    const w=document.createElement('div'); w.className='w'; w.textContent=L.words; a.append(w);
    if(L.chg){ const g=document.createElement('div'); g.className='chg'; g.textContent=L.chg; a.append(g); }
    const bar=document.createElement('div'); bar.className='bar'; const p1=document.createElement('button'); p1.textContent='Play'; p1.onclick=()=>playRange(L.a,L.b,false);
    const p2=document.createElement('button'); p2.textContent='Loop slow'; p2.onclick=()=>playRange(L.a,L.b,true); bar.append(p1,p2); a.append(bar);
    const c=document.createElement('div'); choice(c,'lip_'+L.id,false,D.lipopts,st); c.append(box(st,'which word, how far off (optional)'));
    row.append(a,c); b.append(row); }); }
function renderExtras(){ $('lipintro').textContent=D.lipintro||'';
  if(D.nudge){ const a=document.createElement('a'); a.className='nudge'; a.href=D.nudge; a.target='_blank'; a.textContent='Open the lip-sync nudge page: set each shot\'s timing yourself, a frame at a time, and paste the offsets back'; $('nudge').append(a); }
  if(D.changes&&D.changes.length){ const b=$('changes'); const h=document.createElement('h2'); h.textContent='What changed since the last cut'; const u=document.createElement('ul');
    D.changes.forEach(([t,s])=>{ const li=document.createElement('li'); const j=document.createElement('a'); j.className='jump'; j.textContent=fmt(t).slice(0,-3); j.onclick=()=>jump(t); li.append(j,'  '+s); u.append(li); }); b.append(h,u); } }
function renderLinks(){ const b=$('links'); (D.links||[]).forEach(([h,t],i)=>{ if(i) b.append(' | '); const a=document.createElement('a'); a.href='../'+h; a.target='_blank'; a.textContent=t; b.append(a); }); }
// only one of the small clips plays at a time, and the film pauses for them
document.addEventListener('play',e=>{ if(e.target.tagName!=='VIDEO') return; document.querySelectorAll('video').forEach(o=>{ if(o!==e.target) o.pause(); }); },true);

function text(){ let s='RARE EARTH ALT-POP __NAME__: NOTES\n\nTIMESTAMPED NOTES ('+S.notes.length+')\n';
  S.notes.forEach(n=>{ s+='- '+label(n.t)+': '+(n.text.trim()||'(no text)')+'\n'; });
  s+='\nLIP SYNC\n'; D.lips.forEach(L=>{ const st=S.lip[L.id]||{}; s+='- '+L.id+' ('+fmt(L.a)+'): '+(st.pick==null?'(not answered)':D.lipopts[st.pick])+(st.text&&st.text.trim()?' — '+st.text.trim():'')+'\n'; });
  s+='\nDECISIONS\n'; D.decisions.forEach(d=>{ const st=S.dec[d.id]||{};
    const ans = d.multi ? ((st.picks||[]).length ? st.picks.map(i=>d.opts[i]).join('; ') : '(nothing ticked)') : (st.pick==null?'(not answered)':d.opts[st.pick]);
    s+='- '+d.title+': '+ans+(st.text&&st.text.trim()?'\n    note: '+st.text.trim():'')+'\n'; });
  if(D.nudge) s+='\n(Lip-sync offsets from the nudge page are copied separately, on that page.)\n';
  return s; }
function out(){ $('out').value=text(); }
$('copy').onclick=async()=>{ const o=$('out'); try{ await navigator.clipboard.writeText(o.value); }catch(e){ o.select(); document.execCommand('copy'); } $('copy').textContent='Copied'; setTimeout(()=>$('copy').textContent='Copy everything',1500); };
$('dl').onclick=()=>{ const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([text()],{type:'text/plain'})); a.download='rare_earth_alt_pop___NAME___notes.txt'; a.click(); };
let armed=0; $('clear').onclick=()=>{ const c=$('clear'); if(Date.now()-armed<4000){ S={notes:[],dec:{},lip:{}}; save(); renderNotes(); renderDec(); renderLips(); c.textContent='Clear all (asks first)'; }
  else { armed=Date.now(); c.textContent='Press again to clear everything'; setTimeout(()=>{ c.textContent='Clear all (asks first)'; },4000); } };
addEventListener('keydown',e=>{ const typing=/TEXTAREA|INPUT|SELECT/.test(document.activeElement.tagName);
  if(e.key==='Escape'){ document.activeElement.blur(); return; } if(typing || e.ctrlKey || e.metaKey || e.altKey) return;
  if(e.key==='n'||e.key==='N'){ e.preventDefault(); addNote(); } else if(e.key===' '){ e.preventDefault(); loop=null; v.paused?v.play():v.pause(); }
  else if(e.key==='ArrowLeft') seek(-1); else if(e.key==='ArrowRight') seek(1); else if(e.key===',') frame(-1); else if(e.key==='.') frame(1);
  else if(e.key==='[') shotStep(-1); else if(e.key===']') shotStep(1); });
load(); renderLinks(); renderExtras(); renderNotes(); renderLips(); renderDec(); out(); tick();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="cut9", choices=sorted(CUTS))
    a = ap.parse_args()
    rev = ROOT / "review"
    (rev / "stills").mkdir(parents=True, exist_ok=True)

    def still(src, t):
        f = YT if src == "yt" else TAKES / src
        out = rev / "stills" / f"{a.name}_{'yt' if src == 'yt' else src.split('__')[0]}_{t:07.2f}.jpg"
        if not out.exists() or out.stat().st_mtime < f.stat().st_mtime:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{(int(round(t * 24)) + 0.5) / 24:.4f}", "-i", str(f), "-frames:v", "1",
                            "-vf", "scale=960:-2", "-q:v", "3", str(out)], check=True)
        return f"stills/{out.name}"

    test = rev / "sync_test.mp4"
    if not test.exists():       # 20 s: a white frame and a 1 kHz beep in the first 1/24 s of every second
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=960x540:r=24:d=20",
                        "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=20",
                        "-vf", "drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='lt(mod(t,1),0.0416)',"
                               "drawbox=x='mod(t,1)*(iw-20)':y=ih-40:w=20:h=40:color=gray:t=fill",
                        "-af", "volume='if(lt(mod(t,1),0.0416),1,0)':eval=frame", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                        "-c:a", "aac", "-b:a", "192k", str(test)], check=True)

    shots = json.loads(subprocess.run(["node", "tools/shots.mjs"], cwd=ROOT / "render", capture_output=True, text=True, check=True).stdout.strip().splitlines()[-1])
    audio = json.load(open(ROOT / "analysis/songmap/audio.json"))
    secs = {s["id"]: s["label"].split(" - ")[0] for s in audio["sections"]}
    kind = {"reused": "remix scene, re-timed", "truesky": "new data scene"}
    C = CUTS[a.name]
    reshot = {l[0] for l in C["lips"]} | {"stillhere"}
    assets = rev / f"{a.name}_assets"

    def globbed(spec):          # copy images into review/<name>_assets/<dir name>/ so the page stands on its own
        if not spec:
            return []
        d, pat = spec
        dst = assets / Path(d).name
        dst.mkdir(parents=True, exist_ok=True)
        res = []
        for f in sorted((ROOT / d).glob(pat)):
            shutil.copy2(f, dst / f.name)
            m = re.match(r"pair_(yt|live)_0*(\d+)\.(\d+)", f.name)
            cap = f"{'YouTube' if m.group(1) == 'yt' else 'Live'} layout, 0:{int(m.group(2)):02d}: Sutro (left), McDonald (right)" if m else f.stem
            res.append([f"{assets.name}/{dst.name}/{f.name}", cap])
        return res

    for d in C["decisions"]:
        for path, _ in list(d.get("vids", [])) + [(p, l) for l, p in d.get("toggle", [])]:
            assert (rev / path).exists(), f"missing {path}"
    data = {
        "shots": [{"id": s["id"], "in": s["t0"], "sec": secs.get(s["sec"], s["sec"]),
                   "desc": f"{s['scene']} · {kind.get(s['status'], s['status'])}" + (C["reshot_tag"] if s["id"] in reshot else "")} for s in shots],
        "lines": [{"t": l["t"], "end": l["end"], "words": l["words"]} for l in audio["lines"]],
        "lips": [{"id": i, "words": w, "a": x, "b": y, "chg": c} for i, w, x, y, c in C["lips"]], "lipopts": LIP_OPTS,
        "links": C["links"], "changes": C["changes"], "nudge": C["nudge"], "lipintro": C["lip_intro"],
        "decisions": [{"id": d["id"], "title": d["title"], "why": d["why"], "opts": d["opts"], "multi": d.get("multi", False),
                       "imgs": [[still(s, t), cap, t if s == "yt" else None] for s, t, cap in d.get("stills", [])],
                       "vids": d.get("vids", []), "toggle": d.get("toggle", []), "wide": globbed(d.get("glob"))} for d in C["decisions"]],
    }
    sources = "".join(f'<option value="{v}">{t}</option>' for v, t in [
        ("../out/rare_earth_alt_pop_yt.mp4", "YouTube layout (1080p)"), ("../out/rare_earth_alt_pop_live.mp4", "Live layout (1080p)"),
        ("sync_test.mp4", "Sync test (flash + beep)")])
    out = rev / f"{a.name}_notes.html"
    out.write_text(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False)).replace("__SOURCES__", sources).replace("__NAME__", a.name))
    print("wrote", out, f"({len(data['shots'])} shots, {len(data['lines'])} lines, {len(data['decisions'])} decisions)")


if __name__ == "__main__":
    main()
