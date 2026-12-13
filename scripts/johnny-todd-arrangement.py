#!/usr/bin/env python3
"""Techno -> riser -> "Johnny Todd" drop -> 4-bar loop, for five REAPER tracks.

Brief: docs/jt.md. Melody: the traditional tune as collected by Frank Kidson
(Traditional Tunes, 1891), via the folkinfo.org transcription (Singing Together,
Autumn 1968). Its 2/4 eighth notes become quarter-note beats here, so the tune
sits as a broad anthem over a 128 BPM four-on-the-floor; the single 3/4 bar is
folded into 4/4.

Tracks (by name, in the current REAPER project):
  Drums Kit  - DrumKit (danja): kick/clap/hats/snare roll
  Drums Perc - Clatter (danja): GM hand percussion (shaker, congas, clave, blocks)
  Bass       - Basilico (danja), Acid model; the closing loop switches to a
               descending eighth-note line in a "Helter Skelter" style
  Melody     - Canticle (danja), Reed model
  Pads       - Canticle (danja), Pad model

Usage:
  python scripts/johnny-todd-arrangement.py            # print a summary only
  python scripts/johnny-todd-arrangement.py --json     # dump every clip as JSON
  python scripts/johnny-todd-arrangement.py --apply    # insert into REAPER

--apply refuses to touch a track that already holds items unless --replace is
given, in which case those tracks' existing items are deleted first.
"""

from __future__ import annotations

import argparse
import json
import sys

TEMPO = 128.0
BEATS_PER_BAR = 4
SEC_PER_BEAT = 60.0 / TEMPO

# Sections as (name, first bar, bar count), bars counted from 0.
INTRO_A = ("Techno A", 0, 16)
INTRO_B = ("Techno B", 16, 16)
RISER = ("Riser", 32, 8)
DROP = ("Drop - Johnny Todd", 40, 16)
LOOP = ("Loop", 56, 16)
LOOP_BARS = 4
TOTAL_BARS = 72

# DrumKit note map (downspout plugins/drumkit/src/drumkit_engine.cpp).
KICK, CLAP, SNARE, CRASH, CHH, TOM_LO, OHH, TOM_HI = 36, 39, 40, 41, 42, 45, 46, 50
# Clatter GM notes.
BONGO_HI, BONGO_LO, CONGA_MUTE, CONGA_OPEN, CONGA_LOW = 60, 61, 62, 63, 64
CABASA, CLAVES, BLOCK_HI, BLOCK_LO, SHAKER = 69, 75, 76, 77, 82

# Johnny Todd in G, (length in beats, MIDI pitch) per bar; 8 bars of 4 beats.
# "Johnny Todd he took a notion / For to sail the ocean wide,
#  And he left his true love behind him / Weeping by the Liverpool tide."
TUNE = [
    [(1, 67), (1, 71), (1, 74), (1, 74)],
    [(1, 76), (1, 76), (1, 74), (1, 71)],
    [(1, 67), (1, 71), (1.5, 74), (0.5, 74)],
    [(1, 72), (1, 71), (2, 69)],
    [(1, 67), (1, 71), (2, 74)],
    [(1.5, 67), (0.5, 71), (0.5, 69), (0.5, 67), (0.5, 66), (0.5, 62)],
    [(1, 67), (1, 71), (1.5, 74), (0.5, 69)],
    [(0.5, 72), (0.5, 72), (1, 71), (2, 67)],
]
for _bar in TUNE:
    assert sum(length for length, _ in _bar) == BEATS_PER_BAR

# Harmony per tune bar, two half-bar chords each.
TUNE_HARMONY = [
    ("G", "G"), ("C", "C"), ("G", "G"), ("D", "D"),
    ("G", "G"), ("Em", "D"), ("G", "D"), ("C", "G"),
]
# The closing loop uses tune bars 1, 2, 7 and 8.
LOOP_TUNE_BARS = [0, 1, 6, 7]

PAD_VOICING = {
    "G": (55, 59, 62, 67),
    "C": (55, 60, 64, 67),
    "D": (54, 57, 62, 66),
    "Em": (55, 59, 64, 67),
    # Open, third-less intro colours.
    "G5": (55, 62, 67),
    "Csus2": (48, 55, 62),
    "Dsus4": (50, 55, 57),
}
BASS_ROOT = {"G": 43, "C": 48, "D": 38, "Em": 40, "A": 45, "B": 47}
INTRO_CYCLE = ["G5", "Csus2", "G5", "Dsus4"]
INTRO_ROOTS = ["G", "C", "G", "D"]


def note(beat, length, pitch, velocity):
    return {
        "start": round(beat, 4),
        "length": round(length, 4),
        "pitch": int(pitch),
        "velocity": max(1, min(127, int(round(velocity)))),
    }


def ramp(i, n, lo, hi):
    return lo + (hi - lo) * (i / max(1, n - 1))


# ---------------------------------------------------------------- drums kit

def kit_groove(bar, *, kick=True, clap=True, closed=True, opened=True):
    b = bar * BEATS_PER_BAR
    out = []
    for beat in range(4):
        t = b + beat
        if kick:
            out.append(note(t, 0.25, KICK, 120))
        if clap and beat in (1, 3):
            out.append(note(t, 0.25, CLAP, 105))
        if opened:
            out.append(note(t + 0.5, 0.25, OHH, 92))
        if closed:
            for s in (0, 1, 3):
                out.append(note(t + s * 0.25, 0.12, CHH, 78 if s == 0 else 55))
    return out


def kit_fill(bar):
    """Tom/snare fill on the bar's last beat (replaces nothing; sits on top)."""
    b = bar * BEATS_PER_BAR + 3
    pitches = [SNARE, TOM_HI, TOM_HI, TOM_LO]
    return [note(b + i * 0.25, 0.2, p, 95 + i * 8) for i, p in enumerate(pitches)]


def drums_kit(section):
    name, first, count = section
    out = []
    for bar in range(first, first + count):
        rel = bar - first
        if section is INTRO_A:
            out += kit_groove(bar, clap=rel >= 12, closed=rel >= 4, opened=rel >= 8)
        elif section is INTRO_B:
            out += kit_groove(bar)
            if rel in (0, 8):
                out.append(note(bar * 4, 1.0, CRASH, 110))
            if rel in (7, 15):
                out += kit_fill(bar)
        elif section is RISER:
            out += kit_groove(bar, kick=rel < 4, clap=False, closed=rel < 4, opened=rel < 6)
        elif section is DROP:
            out += kit_groove(bar)
            if rel in (0, 8):
                out.append(note(bar * 4, 1.0, CRASH, 118))
            if rel in (7, 15):
                out += kit_fill(bar)
    if section is RISER:
        out += snare_roll(first)
    return out


def snare_roll(first):
    """Accelerating snare roll over the 8-bar riser; the final beat is silent."""
    plan = [(2, 1.0), (2, 0.5), (2, 0.25), (1, 0.25), (1, 0.125)]
    hits = []
    t = first * 4.0
    for bars, step in plan:
        end = t + bars * 4
        if step == 0.125:
            end -= 1.0  # leave the last beat empty before the drop
        while t < end - 1e-9:
            hits.append(t)
            t += step
        t = end
    n = len(hits)
    return [note(h, 0.1, SNARE, ramp(i, n, 45, 127)) for i, h in enumerate(hits)]


def loop_kit():
    out = []
    for rel in range(LOOP_BARS):
        out += kit_groove(rel)
    out.append(note(0, 1.0, CRASH, 100))
    out += kit_fill(LOOP_BARS - 1)
    return out


# ---------------------------------------------------------------- percussion

CONGA_BAR = [(0.75, CONGA_OPEN, 90), (1.5, CONGA_LOW, 100), (2.5, CONGA_OPEN, 85),
             (2.75, CONGA_OPEN, 75), (3.5, CONGA_LOW, 100), (3.75, CONGA_MUTE, 70)]
SON_CLAVE_2BAR = [0, 1.5, 3, 5, 6]  # 3-2 son clave
BLOCKS_2BAR = [(1.75, BLOCK_HI), (3.25, BLOCK_HI), (6.5, BLOCK_LO)]


def perc_bar(bar, *, shaker=True, conga=True, clave=False, blocks=False, shaker_vel=1.0):
    b = bar * 4
    out = []
    if shaker:
        for s in range(16):
            out.append(note(b + s * 0.25, 0.12, SHAKER, (72 if s % 2 else 52) * shaker_vel))
    if conga:
        out += [note(b + t, 0.2, p, v) for t, p, v in CONGA_BAR]
    if clave:
        out += [note(b - (bar % 2) * 4 + t, 0.15, CLAVES, 96)
                for t in SON_CLAVE_2BAR if (bar % 2) * 4 <= t < (bar % 2) * 4 + 4]
    if blocks:
        out += [note(b - (bar % 2) * 4 + t, 0.15, p, 80)
                for t, p in BLOCKS_2BAR if (bar % 2) * 4 <= t < (bar % 2) * 4 + 4]
    return out


def drums_perc(section):
    name, first, count = section
    out = []
    for bar in range(first, first + count):
        rel = bar - first
        if section is INTRO_A:
            if rel >= 8:
                out += perc_bar(bar, conga=rel >= 12)
        elif section is INTRO_B:
            out += perc_bar(bar, blocks=True)
        elif section is RISER:
            if rel < 6:
                out += perc_bar(bar, conga=rel < 4, shaker_vel=0.8 + rel * 0.08)
            else:
                b = bar * 4
                steps = 16 if rel == 6 else 12
                out += [note(b + s * 0.25, 0.2, CONGA_OPEN, 70 + s * 3) for s in range(steps)]
        elif section is DROP:
            out += perc_bar(bar, clave=True)
            if rel in (7, 15):
                b = bar * 4 + 3
                out += [note(b + i * 0.25, 0.2, p, 100)
                        for i, p in enumerate([BONGO_HI, BONGO_HI, BONGO_LO, BONGO_LO])]
    return out


def loop_perc():
    out = []
    for rel in range(LOOP_BARS):
        out += perc_bar(rel, clave=True, blocks=True)
    return out


# ---------------------------------------------------------------- bass

def bass_beat(t, root, octave_pop=False):
    """Rolling off-kick 16ths: the kick owns the downbeat."""
    return [
        note(t + 0.25, 0.2, root, 88),
        note(t + 0.5, 0.2, root + (12 if octave_pop else 0), 118),
        note(t + 0.75, 0.2, root, 92),
    ]


def bass(section):
    name, first, count = section
    out = []
    for bar in range(first, first + count):
        rel = bar - first
        b = bar * 4
        if section is INTRO_A:
            if rel >= 8:
                root = BASS_ROOT["G"]
                for beat in range(4):
                    r = 41 if (rel == 15 and beat == 3) else root  # F turnaround
                    out += bass_beat(b + beat, r)
        elif section is INTRO_B:
            root = BASS_ROOT[INTRO_ROOTS[rel % 4]]
            for beat in range(4):
                out += bass_beat(b + beat, root, octave_pop=(rel % 4 == 3 and beat % 2 == 1))
        elif section is RISER:
            if rel < 4:
                out += [note(b + e * 0.5, 0.4, 43, 80 + rel * 8) for e in range(8)]
            else:
                root = [45, 47, 48, 50][rel - 4]
                steps = 16 if rel < 7 else 12
                out += [note(b + s * 0.25, 0.2, root, 90 + s * 2) for s in range(steps)]
        elif section is DROP:
            out += tune_bass(b, (rel % 8))
    return out


def tune_bass(b, tune_bar):
    first_half, second_half = TUNE_HARMONY[tune_bar]
    out = []
    for beat in range(4):
        chord = first_half if beat < 2 else second_half
        out += bass_beat(b + beat, BASS_ROOT[chord], octave_pop=(beat == 3))
    return out


# Closing loop: a driving, stepwise-descending eighth-note line in the manner
# of late-60s heavy rock (cf. the Beatles' "Helter Skelter"): straight eighths,
# hard downbeat accents, each bar falling and the loop resetting to the top.
# Fits the loop harmony G | C | G-D | C-G.
LOOP_DESCENT = [
    [43, 43, 43, 43, 42, 42, 40, 40],  # G G G G F# F# E E
    [48, 48, 48, 48, 47, 47, 45, 45],  # C C C C B  B  A A
    [43, 43, 42, 42, 40, 40, 38, 38],  # G G F# F# E E D D
    [48, 48, 47, 47, 45, 45, 43, 43],  # C C B  B  A A G G
]


def loop_bass():
    out = []
    for rel, bar in enumerate(LOOP_DESCENT):
        for e, pitch in enumerate(bar):
            velocity = 122 if e % 2 == 0 else 96
            if e == 0:
                velocity = 127
            out.append(note(rel * 4 + e * 0.5, 0.42, pitch, velocity))
    return out


# ---------------------------------------------------------------- melody

RIFF = [(0.0, 67), (0.75, 71), (1.5, 74), (2.25, 74), (3.0, 76), (3.5, 74)]
RIFF_TURN = [(0.0, 74), (0.75, 72), (1.5, 71), (2.25, 69), (3.0, 67)]


def tune_bar_notes(b, tune_bar, transpose=0, velocity=105):
    out = []
    t = b
    for i, (length, pitch) in enumerate(TUNE[tune_bar]):
        accent = 8 if i == 0 else 0
        out.append(note(t, length * 0.94, pitch + transpose, velocity + accent))
        t += length
    return out


def melody(section):
    name, first, count = section
    out = []
    for bar in range(first, first + count):
        rel = bar - first
        b = bar * 4
        if section is INTRO_B and rel >= 4:
            pattern = RIFF_TURN if rel % 4 == 3 else RIFF
            out += [note(b + t, 0.22, p, 92) for t, p in pattern]
        elif section is RISER:
            if rel < 4:
                out += [note(b + e * 0.5, 0.3, 74, 70 + rel * 10 + e) for e in range(8)]
            elif rel < 6:
                arp = [67, 71, 74, 79]
                out += [note(b + s * 0.25, 0.2, arp[s % 4], 90 + (rel - 4) * 10 + s)
                        for s in range(16)]
            elif rel == 6:
                scale = [67, 69, 71, 72, 74, 76, 78, 79, 81, 83, 84, 86, 88, 90, 91, 93]
                out += [note(b + s * 0.25, 0.2, p, 100 + s) for s, p in enumerate(scale)]
            else:
                out.append(note(b, 2.9, 91, 120))  # held top G, then silence
        elif section is DROP:
            transpose = 0 if rel < 8 else 12
            out += tune_bar_notes(b, rel % 8, transpose, 104 if rel < 8 else 112)
    return out


def loop_melody():
    out = []
    for rel, tune_bar in enumerate(LOOP_TUNE_BARS):
        out += tune_bar_notes(rel * 4, tune_bar, 12, 108)
    return out


# ---------------------------------------------------------------- pads

def chord(t, length, name, velocity):
    return [note(t, length, p, velocity) for p in PAD_VOICING[name]]


def pads(section):
    name, first, count = section
    out = []
    for bar in range(first, first + count):
        rel = bar - first
        b = bar * 4
        if section is INTRO_A:
            if rel >= 12 and rel % 4 == 0:
                out += chord(b, 16 - 0.1, "G5", 60)
        elif section is INTRO_B:
            out += chord(b, 4 - 0.05, INTRO_CYCLE[rel % 4], 72)
        elif section is RISER:
            tops = [67, 69, 71, 72, 74, 76, 78, 79]
            length = 4 - 0.05 if rel < 7 else 3.0
            out += [note(b, length, p, 70 + rel * 6) for p in (55, 62, tops[rel])]
        elif section is DROP:
            out += tune_pads(b, rel % 8)
    return out


def tune_pads(b, tune_bar):
    first_half, second_half = TUNE_HARMONY[tune_bar]
    if first_half == second_half:
        return chord(b, 4 - 0.05, first_half, 80)
    return chord(b, 2 - 0.05, first_half, 80) + chord(b + 2, 2 - 0.05, second_half, 78)


def loop_pads():
    out = []
    for rel, tune_bar in enumerate(LOOP_TUNE_BARS):
        out += tune_pads(rel * 4, tune_bar)
    return out


# ---------------------------------------------------------------- assembly

TRACKS = ["Drums Kit", "Drums Perc", "Bass", "Melody", "Pads"]
SECTION_BUILDERS = {
    "Drums Kit": (drums_kit, loop_kit),
    "Drums Perc": (drums_perc, loop_perc),
    "Bass": (bass, loop_bass),
    "Melody": (melody, loop_melody),
    "Pads": (pads, loop_pads),
}


def build():
    """Return {track_name: [clip, ...]}; clip notes are relative to clip start, in beats."""
    clips = {}
    for track in TRACKS:
        section_fn, loop_fn = SECTION_BUILDERS[track]
        track_clips = []
        for section in (INTRO_A, INTRO_B, RISER, DROP):
            name, first, count = section
            notes = section_fn(section)
            if not notes:
                continue
            offset = first * 4
            for n in notes:
                n["start"] = round(n["start"] - offset, 4)
                assert 0 <= n["start"] < count * 4, (track, name, n)
            track_clips.append({"name": name, "bar": first, "bars": count, "notes": notes})
        loop_notes = loop_fn()
        name, first, count = LOOP
        for k in range(count // LOOP_BARS):
            track_clips.append({
                "name": f"Loop {k + 1}",
                "bar": first + k * LOOP_BARS,
                "bars": LOOP_BARS,
                "notes": [dict(n) for n in loop_notes],
            })
        clips[track] = track_clips
    return clips


def summary(clips):
    for track, track_clips in clips.items():
        total = sum(len(c["notes"]) for c in track_clips)
        parts = ", ".join(f"{c['name']}({len(c['notes'])})" for c in track_clips)
        print(f"{track:10s} {total:5d} notes: {parts}")
    print(f"{TOTAL_BARS} bars at {TEMPO:g} BPM = {TOTAL_BARS * 4 * SEC_PER_BEAT:.1f} s")


def apply(clips, replace=False):
    import reapy
    from reapy import reascript_api as RPR

    project = reapy.Project()
    if RPR.GetPlayState() != 0:
        RPR.OnStopButton()
    by_name = {t.name: t for t in project.tracks}
    missing = [t for t in TRACKS if t not in by_name]
    if missing:
        sys.exit(f"Missing tracks in current project: {missing}")
    occupied = [t for t in TRACKS if by_name[t].n_items]
    if occupied and not replace:
        sys.exit(f"Tracks already hold items: {occupied}. Use --replace to clear them.")

    for track_name in TRACKS:
        track = by_name[track_name]
        if replace:
            for i in range(RPR.CountTrackMediaItems(track.id) - 1, -1, -1):
                item = RPR.GetTrackMediaItem(track.id, i)
                RPR.DeleteTrackMediaItem(track.id, item)
        count = 0
        for clip in clips[track_name]:
            start = clip["bar"] * 4 * SEC_PER_BEAT
            end = start + clip["bars"] * 4 * SEC_PER_BEAT
            item = RPR.CreateNewMIDIItemInProj(track.id, start, end, False)[0]
            take = RPR.GetActiveTake(item)
            RPR.GetSetMediaItemTakeInfo_String(take, "P_NAME", clip["name"], True)
            for n in clip["notes"]:
                t0 = start + n["start"] * SEC_PER_BEAT
                t1 = t0 + n["length"] * SEC_PER_BEAT
                p0 = RPR.MIDI_GetPPQPosFromProjTime(take, t0)
                p1 = RPR.MIDI_GetPPQPosFromProjTime(take, t1)
                RPR.MIDI_InsertNote(take, False, False, p0, p1, 0, n["pitch"], n["velocity"], True)
                count += 1
            RPR.MIDI_Sort(take)
        print(f"{track_name}: {len(clips[track_name])} items, {count} notes")

    # Regions for the form (cleared first when replacing, so reruns don't stack).
    regions = [INTRO_A, INTRO_B, RISER, DROP, LOOP]
    if replace:
        for idx in range(RPR.CountProjectMarkers(project.id, 0, 0)[0] - 1, -1, -1):
            RPR.DeleteProjectMarkerByIndex(project.id, idx)
    for name, first, count in regions:
        RPR.AddProjectMarker2(
            project.id, True, first * 4 * SEC_PER_BEAT,
            (first + count) * 4 * SEC_PER_BEAT, name, -1, 0,
        )
    RPR.UpdateArrange()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="dump clips as JSON")
    parser.add_argument("--apply", action="store_true", help="insert into the open REAPER project")
    parser.add_argument("--replace", action="store_true", help="with --apply, clear existing items")
    args = parser.parse_args()
    clips = build()
    if args.json:
        json.dump(clips, sys.stdout, indent=1)
        print()
    else:
        summary(clips)
    if args.apply:
        apply(clips, replace=args.replace)


if __name__ == "__main__":
    main()
