"""The words as SUNG on the HALYS trailer render (checked against unprompted Whisper large-v3 and the vocal stem), with the
section each line belongs to. `align` is the spelling given to the aligners (phonetic where the sung form differs from
the lyric sheet: "Haylees", "Thaylees"); `w` is the display word.

    import sung; L = sung.build()   # -> [{id, section, kind, text, words:[display], align:[aligner spelling]}]
"""
LINES = [
    # id, section, kind, text (display; aligner overrides in {display: align})
    (1, 'Verse', 'lead', 'The River Halys on the sixth year of the war'),
    (2, 'Verse', 'lead', 'Lydians and Medes slew each other on the shore'),
    (3, 'Verse', 'lead', 'Sun burning on the bronze exchanging'),
    (4, 'Verse', 'lead', 'turns and strikes when light went strange'),
    (5, 'Pre-Chorus', 'lead', 'A halo in the sky warriors awed'),
    (6, 'Pre-Chorus', 'lead', 'by the vacant eye of a god'),
    (7, 'Chorus', 'lead', 'Daylight turned to shade'),
    (8, 'Chorus', 'lead', 'eye of gods above'),
    (9, 'Chorus', 'lead', 'Throw down your blade'),
    (10, 'Chorus', 'lead', 'Go home to the ones you love'),
    (11, 'Break', 'lead', 'What was it like when reality suddenly broke'),
    (12, 'Build', 'lead', 'Thales foretold the sun would go dark'),
    (13, 'Build', 'lead', 'Warriors behold'),
    (14, 'Build', 'lead', 'a sudden spark'),
    (15, 'Final Chorus', 'lead', 'Shadow turned to day'),
    (16, 'Final Chorus', 'lead', 'Sunlight from above'),
    (17, 'Final Chorus', 'lead', 'Throw down your blade'),
    (18, 'Final Chorus', 'lead', 'Home to the ones you love'),
    (19, 'Climax', 'chant', 'Throw down your blade'),
    (20, 'Climax', 'chant', 'Throw down your blade'),
]
ALIGN = {'Halys': 'haylees', 'Thales': 'thaylees', 'Lydians': 'lydians', 'Medes': 'meeds'}
DISPLAY = {'Halys': 'Haylees', 'Thales': 'Thaylees'}          # how the singer pronounces it (shown in the map)
# syllables of multi-syllable words (display spelling, as sung)
SYL = {'River': ['Ri', 'ver'], 'Haylees': ['Hay', 'lees'], 'Lydians': ['Ly', 'di', 'ans'], 'other': ['oth', 'er'],
       'burning': ['burn', 'ing'], 'exchanging': ['ex', 'chang', 'ing'], 'halo': ['ha', 'lo'],
       'warriors': ['war', 'riors'], 'Warriors': ['War', 'riors'], 'vacant': ['va', 'cant'], 'Daylight': ['Day', 'light'],
       'above': ['a', 'bove'], 'reality': ['re', 'al', 'i', 'ty'], 'suddenly': ['sud', 'den', 'ly'],
       'Thaylees': ['Thay', 'lees'], 'foretold': ['fore', 'told'], 'behold': ['be', 'hold'], 'sudden': ['sud', 'den'],
       'Shadow': ['Sha', 'dow'], 'Sunlight': ['Sun', 'light']}


def build():
    out = []
    for i, sec, kind, text in LINES:
        words = text.split()
        out.append(dict(id=i, section=sec, kind=kind, text=' '.join(DISPLAY.get(w, w) for w in words),
                        words=[DISPLAY.get(w, w) for w in words], align=[ALIGN.get(w, w) for w in words]))
    return out
