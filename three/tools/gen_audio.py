"""Makes public/assets/audio/ from the Sonniss GameAudioGDC 2026 bundle (royalty free for use in
games, but not to be passed on as raw recordings, so the originals stay out of this repository).

    pip install numpy scipy soundfile        (and ffmpeg)
    python3 tools/gen_audio.py "<folder with the unpacked bundle>" [names...]

Every sound is cut, layered and levelled from the recordings named in SRC. Loops are written with
PAD seconds of themselves before and after: MP3 decoders shift the start by a few milliseconds, and
with the extra sound around it the loop points (PAD .. PAD + length) fit whatever the shift.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfiltfilt

SR = 44100
PAD = 0.12
HERE = Path(__file__).resolve().parent.parent
OUT = HERE / 'public/assets/audio'

# short name -> the recording it comes from (a file name pattern, unique in the bundle)
SRC = {
    'cuts': 'WEAPSwrd_Sword Slide*', 'metalhit': 'METLImpt_METAL SWING*', 'scrape': 'METLFric_SWING*', 'slice': 'DSGNStngr_Action*',
    'whip': 'WEAPWhip_*', 'rush': 'WINDDsgn_Wind, Rush*', 'holy': 'MAGAngl_*', 'spark': 'GAMEMisc_Magic Creation*', 'orc': 'CREAHmn_Designed Orc*',
    'astonish': 'magic, energy flow*', 'evil': 'magic, action gesture*', 'drone': 'magic, drone*', 'arc': 'ELECArc_ArcDesign15*', 'arcup': 'ELECArc_ArcPower*', 'buzz': 'ELECBuzz_*', 'elec': 'ELECMisc_*',
    'boom': 'EffectiveTrailer_Booms_Vol2_075*', 'boom2': 'EffectiveTrailer_Booms_Vol2_214*', 'blast': 'EXPLDsgn_*', 'thunder': 'THUN_Interior*', 'drop': 'DSGNBass_*Fast 16*', 'debris': 'Woosh Debris*', 'jet': 'AEROJet_Blast*',
    'fire': 'FIREBurn_*', 'firewhoosh': 'FIREWhsh_*', 'glass': 'GLASMvmt_*', 'ice': 'ICEBrk_*', 'collect': 'UIAlert_Collect*', 'shimmer': 'DSGNStngr_Power*', 'chord': 'Impact Hit Rapid*', 'braam': 'Transition Braam*',
    'accept': 'Interface Accept*', 'deny': 'Interface Deny*', 'pop': 'Interface Pop*', 'click': 'UIClick_*', 'latch': 'MECHLtch_*', 'case': 'OBJLug_Case_Closed*', 'tap': 'METLImpt_Metal Old*', 'pipe': 'GOREMisc_Concrete*', 'lowmetal': 'DSGNImpt_Metal*',
    'gravel': 'FFG002*', 'floor': 'FFW003*', 'cloth': 'FOLYClth_ClothMovement24*', 'pat': 'FOLYClth_SinglePats*', 'punches': 'FGHTImpt_4 x*', 'punch': 'FGHTImpt_Combat*',
    'yell_m': 'VOXMale_Male Adventurer*', 'aiyah': 'VOXMale_Warrior Opp*', 'dying_m': 'VOXReac_Construction*', 'gasp_m': 'HMNBrth_Police*', 'pant_m': 'HMNBrth_Panting*', 'exhale': 'CREAHmn_Violent*', 'ghost': 'CREAEthr_Ethereal*',
    'breath_f': 'VOXFem_Anime, Adult*', 'exhale_f': 'VOXFem_Anime, Schoolgirl*', 'yell_f': 'VOXFem_Anime, Warrior Elf*', 'grunt_f': 'HMNBrth_British*', 'dying_f': 'VOXReac_British*',
    'headshot': 'VOXMale_Announcer*Headshot*', 'objective': 'VOXMale_Announcer*Objective*', 'ten': 'VOXFutz_Announcer*Ten Kills*', 'monster': 'VOXFutz_Announcer*Monster Kill*',
    'horn_low': 'DSGNBram*Huge-32*', 'horn': 'DSGNBram*Huge-67*', 'cheer': 'CRWDCheer_*', 'alarm': 'EffectiveTrailer_Alarms_Vol2_Half*', 'alarm2': 'EffectiveTrailer_Alarms_Vol2_Quarter*',
    'bells': '25 Church Bells*', 'factory': 'AMBRoom_Factory*', 'industrial': 'Dark Industrial*', 'mystic': 'DSGNSynth_Dark*', 'reactor': 'DSGNSynth_Scifi*', 'wind': 'WINDInt_Loop*', 'meadow': 'AMBSwmp_*', 'jungle': 'AMBTrop_*', 'rain': 'RAINConc_*',
}


def find(name):
    hit = sorted(ROOT.rglob(SRC[name]))
    if not hit:
        raise SystemExit(f'{SRC[name]} not found under {ROOT}')
    return hit[0]


def read(name, a=0.0, b=None, mono=True):
    """Seconds a..b of a recording at SR, shape (n,) or (n, 2)."""
    cut = ['-ss', str(a)] + ([] if b is None else ['-t', str(b - a)])
    with tempfile.NamedTemporaryFile(suffix='.wav') as t:      # by ffmpeg: it accepts every file of the bundle
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *cut, '-i', find(name), '-c:a', 'pcm_f32le', t.name], check=True)
        x, rate = sf.read(t.name, always_2d=True)
    x = x.mean(1) if mono else (x[:, :2] if x.shape[1] > 1 else np.repeat(x, 2, 1))
    g = np.gcd(SR, rate)
    return resample_poly(x, SR // g, rate // g, axis=0)


def band(x, lo=None, hi=None, order=2):
    if lo: x = sosfiltfilt(butter(order, lo, 'high', fs=SR, output='sos'), x, axis=0)
    if hi: x = sosfiltfilt(butter(order, hi, 'low', fs=SR, output='sos'), x, axis=0)
    return x


def fade(x, a=0.003, b=0.06):
    x = x.copy()
    n, m = min(int(a * SR), len(x)), min(int(b * SR), len(x))
    r = (lambda v: v[:, None]) if x.ndim > 1 else (lambda v: v)
    if n: x[:n] *= r(np.linspace(0, 1, n))
    if m: x[-m:] *= r(np.cos(np.linspace(0, np.pi / 2, m)) ** 2)
    return x


def pitch(x, k):
    """Plays x k times faster (and higher)."""
    return np.interp(np.arange(0, len(x) - 1, k), np.arange(len(x)), x)


def unit(x): return x / (np.abs(x).max() + 1e-9)


def mix(*parts):
    """Adds (sound, start seconds, gain) together; every sound counts at full level first."""
    out = np.zeros(max(int(s * SR) + len(x) for x, s, _ in parts))
    for x, s, g in parts: out[int(s * SR):int(s * SR) + len(x)] += unit(x) * g
    return out


def hit(name, at, length=0.5, before=0.01, k=1.0, lo=None, hi=None, tail=None):
    """One blow out of a recording: starts just before the loudest moment near `at`."""
    x = read(name, max(0, at - 0.05), at + length * k + 0.3)
    e = np.abs(x)[:int(0.35 * SR)]
    s = int(np.argmax(e > e.max() * 0.35))
    x = x[max(0, s - int(before * SR)):][:int(length * k * SR)]
    if k != 1: x = pitch(x, k)
    return fade(band(x, lo, hi), 0.002, tail or min(0.12, length * 0.4))


def loop(x, cross):
    """Cuts x into a loop: its last `cross` seconds fade into its first."""
    n = int(cross * SR)
    t = np.linspace(0, np.pi / 2, n)
    a, b = np.sin(t), np.cos(t)
    if x.ndim > 1: a, b = a[:, None], b[:, None]
    out = x[:-n].copy()
    out[:n] = x[:n] * a + x[-n:] * b
    return out


def part(name, a, b, k=1.0, fa=0.01, fb=0.15, lo=None, hi=None):
    x = band(read(name, a, b), lo, hi)
    return fade(pitch(x, k) if k != 1 else x, fa, fb)


# name -> (level dB of the loudest 50 ms, function). Loops return stereo and are listed in LOOPS.
S = {}


def sound(name, db):
    def deco(f):
        S[name] = (db, f)
        return f
    return deco


def one(name, db, f): S[name] = (db, f)


# --- weapons ---
one('blade', -13, lambda: mix((hit('cuts', 2.3, .4, k=1.15), 0, .6), (part('scrape', 0, .5, 1.25, .005, .2, lo=500), 0, .5), (part('holy', .1, .7, 1.7, .02, .3), 0, .25)))
one('blade_hit', -12, lambda: mix((hit('metalhit', .09, .5, k=1.25, lo=250), 0, .8), (hit('tap', .13, .25, k=.8), 0, .4)))
one('repeater', -15, lambda: mix((hit('arc', .02, .12, k=1.5, lo=500), 0, .55), (hit('punch', .02, .11, k=1.7, lo=150), 0, .7), (hit('latch', 0, .08, k=1.3), 0, .5)))
one('thunder', -7, lambda: mix((part('blast', 0, .8, 1.15, .001, .4), 0, .8), (hit('punches', 2.2, .3, k=.8), 0, .7), (part('thunder', 1.85, 3.6, 1.6, .02, .8, hi=1400), .02, .6), (hit('elec', .02, .5, k=1.3, lo=900), 0, .35), (hit('case', 0, .2, k=.9), .52, .28)))
one('pulse', -16, lambda: mix((hit('collect', 0, .15, k=1.25), 0, .8), (hit('drop', .2, .16, k=2.6), 0, .5), (hit('arc', .3, .1, k=1.2, lo=1200), 0, .25)))
one('fireball', -10, lambda: mix((part('firewhoosh', .15, 1.1, 1.35, .003, .4), 0, .9), (hit('punches', 1.2, .3, k=.65), 0, .7), (part('jet', .3, 1.0, 1.4, .01, .4), 0, .35)))
one('disintegrate', -8, lambda: mix((part('ice', .1, 1.25, 1.1, .002, .5), 0, .6), (part('elec', 0, 1.3, .8, .002, .7), 0, .7), (part('drop', .15, 1.5, 1.5, .002, .6), 0, .8), (part('evil', 3, 4.4, 1.6, .02, .9, lo=300), .05, .35)))
one('overload', -14, lambda: mix((part('horn_low', .15, .7, 2, .01, .3), 0, .8), (hit('elec', 0, .3, k=.7), 0, .5)))
one('boom', -5, lambda: mix((part('blast', 0, 1.3, .72, .001, .5), 0, .9), (part('boom', .25, 2.4, 1.1, .001, 1.3, hi=1200), 0, .9), (part('debris', .2, 1.3, .8, .02, .6), .06, .4), (part('firewhoosh', .3, 1.6, .8, .02, .7), .05, .35)))
one('pop', -13, lambda: mix((hit('blast', .0, .28, k=1.7), 0, .7), (hit('elec', .05, .25, k=1.7, lo=700), 0, .5)))
one('ricochet', -19, lambda: mix((hit('pipe', .03, .22, k=1.5), 0, .6), (hit('tap', .29, .15, k=1.6), 0, .5)))
one('empty', -17, lambda: mix((hit('click', 0, .1, k=.8), 0, .8), (hit('latch', 0, .12, k=1.2), .02, .5)))
one('switch', -18, lambda: mix((hit('latch', 0, .15, k=1.0), 0, .8), (hit('case', 0, .18, k=1.4), .07, .5), (part('cloth', .1, .45, 1.3, .01, .15), 0, .2)))
# --- what happens to fighters ---
one('hit', -16, lambda: mix((hit('pop', 0, .1, k=1.4), 0, .8), (hit('tap', .13, .1, k=1.5, lo=1200), 0, .4)))
one('frag', -11, lambda: mix((hit('accept', 0, .3, k=.8), 0, .7), (hit('punch', 0, .4, k=.8), 0, .7), (part('metalhit', .1, 1.0, 1.5, .005, .6, lo=700), 0, .3)))
one('land', -15, lambda: mix((hit('pat', .12, .2, k=.75), 0, .9), (hit('punches', .2, .2, k=.7, hi=900), 0, .5), (part('cloth', .1, .4, 1.1, .01, .1), 0, .25)))
one('pad', -12, lambda: mix((part('rush', .05, .95, 1.0, .01, .4), 0, .7), (hit('drop', .2, .5, k=1.9), 0, .7), (part('collect', 0, .25, .7, .002, .1), 0, .4)))
one('teleport', -12, lambda: mix((part('spark', .2, 1.5, 1.2, .01, .6), 0, .7), (part('ice', .1, .8, 1.5, .01, .4), 0, .35), (part('rush', .05, .8, .7, .05, .4), 0, .5)))
one('respawn', -13, lambda: mix((part('holy', 0, 1.6, 1.15, .02, .9), 0, .8), (part('rush', .1, .9, .8, .1, .4), 0, .4)))
one('burn', -9, lambda: mix((part('firewhoosh', .2, 1.7, .9, .01, .7), 0, .9), (part('ghost', .05, 1.4, 1.0, .02, .5), .05, .5)))
one('weapon', -13, lambda: mix((hit('latch', 0, .25, k=.8), 0, .8), (hit('case', 0, .25), .1, .7), (hit('cuts', 4.35, .3, k=1.3, lo=900), .05, .3)))
one('health', -14, lambda: mix((part('holy', .1, 1.0, 1.6, .02, .5), 0, .8), (hit('accept', 0, .2, k=1.2), 0, .4)))
one('armor', -13, lambda: mix((hit('metalhit', .09, .6, k=1.1, lo=200), 0, .7), (hit('tap', .13, .3, k=.7), .06, .5), (hit('accept', 0, .2), .02, .3)))
one('power', -8, lambda: mix((part('shimmer', .05, 1.3, .9, .005, .6), 0, .8), (part('horn_low', .15, 2.2, 1.5, .01, 1.1), 0, .7), (part('arcup', 6.0, 7.2, 1.0, .02, .5), 0, .3)))
one('item_back', -19, lambda: part('spark', .9, 1.8, 1.4, .02, .5))
# --- voices: men, women, and Karn ---
one('jump_m1', -17, lambda: part('exhale', 0, .3, 1.1, .005, .1)); one('jump_m2', -17, lambda: part('gasp_m', 0, .25, .95, .005, .08))
one('jump_f1', -17, lambda: part('exhale_f', .05, .38, .95, .005, .1)); one('jump_f2', -17, lambda: part('breath_f', 0, .35, .95, .005, .12))
one('jump_k1', -17, lambda: mix((part('exhale', 0, .3, .6, .005, .1), 0, .8), (hit('lowmetal', .02, .4, k=1.6), 0, .5))); one('jump_k2', -17, lambda: mix((part('gasp_m', 0, .25, .55, .005, .1), 0, .8), (hit('lowmetal', .02, .4, k=1.8), 0, .5)))
one('pain_m1', -14, lambda: part('yell_m', .03, .32, .92, .004, .1)); one('pain_m2', -14, lambda: part('dying_m', 0, .38, 1.1, .004, .14))
one('pain_f1', -14, lambda: part('dying_f', 0, .36, 1.05, .004, .12)); one('pain_f2', -14, lambda: part('grunt_f', .05, .5, 1.12, .004, .15))
one('pain_k1', -13, lambda: mix((part('yell_m', .03, .32, .6, .004, .1), 0, .7), (hit('metalhit', .09, .5, k=.7), 0, .6))); one('pain_k2', -13, lambda: mix((part('orc', .1, .6, .8, .01, .2), 0, .7), (hit('pipe', .03, .3, k=.7), 0, .5)))
one('death_m1', -12, lambda: part('dying_m', 0, 1.1, .97, .004, .45)); one('death_m2', -12, lambda: part('dying_m', 1.9, 3.0, 1.0, .01, .45))
one('death_f1', -12, lambda: part('dying_f', 0, 1.4, .95, .004, .5)); one('death_f2', -12, lambda: part('yell_f', .04, 1.2, .98, .004, .35))
one('death_k1', -11, lambda: mix((part('orc', .05, 1.6, .7, .01, .6), 0, .7), (part('lowmetal', 0, 2.2, .9, .005, 1), .1, .7))); one('death_k2', -11, lambda: mix((part('dying_m', 0, 1.0, .55, .01, .5), 0, .7), (hit('metalhit', .09, 1.2, k=.6), .1, .7)))
one('fall_m1', -14, lambda: part('dying_m', 2.9, 4.7, .9, .02, 1.3)); one('fall_m2', -14, lambda: part('aiyah', 0, .75, .7, .01, .5))
one('fall_f1', -14, lambda: part('yell_f', .04, 1.2, .72, .01, .9)); one('fall_f2', -14, lambda: part('yell_f', .1, 1.2, .8, .01, .8))
one('fall_k1', -13, lambda: part('orc', .05, 2.2, .75, .02, 1.3)); one('fall_k2', -13, lambda: part('orc', .3, 2.4, .65, .02, 1.3))
# --- steps: the cleanest single steps of two walks, with weight from other recordings ---
def steps(name, k):
    """The k-th clean step of a walk: a short burst that stands alone."""
    x = band(read(name, 0, 30), 60); n = int(.01 * SR); e = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)); found = []
    for i in range(12, len(e) - 30):
        if e[i] == e[i - 8:i + 18].max() and e[i] > np.percentile(e, 88) and e[i - 11:i - 6].max() < e[i] * .3: found.append((e[i + 12:i + 22].mean() / e[i], i))
    i = sorted(found)[k][1]
    return fade(x[max(0, i * n - int(.03 * SR)):i * n + int(.17 * SR)], .008, .09)
for i in range(3):
    one(f'step_stone{i + 1}', -20, lambda i=i: mix((steps('floor', i), 0, .7), (hit('pat', .12, .14, k=.9 + .1 * i, hi=1500), .01, .7)))
    one(f'step_metal{i + 1}', -20, lambda i=i: mix((steps('floor', i), 0, .5), (hit('lowmetal', .02, .28, k=2.2 + .3 * i, lo=120), .01, .6), (hit('tap', .13, .12, k=.7 + .1 * i, hi=4000), .01, .25)))
    one(f'step_sand{i + 1}', -21, lambda i=i: mix((steps('gravel', i), 0, .8), (hit('pat', .12, .14, k=.8 + .08 * i, hi=900), .01, .5)))
# --- the game speaks ---
one('ann_headshot', -11, lambda: part('headshot', 0, 1.1, 1, .005, .2)); one('ann_objective', -11, lambda: part('objective', 0, 1.25, 1, .005, .1)); one('ann_ten', -11, lambda: part('ten', 0, 2.0, 1, .005, .4)); one('ann_monster', -11, lambda: part('monster', 0, 3.6, 1, .005, .5))
one('flag_taken', -11, lambda: mix((part('horn', .1, 2.0, 1.5, .02, .8), 0, .9), (hit('cuts', 6.35, .5), 0, .3)))
one('flag_alarm', -11, lambda: mix((part('horn_low', .1, 1.4, 1.5, .02, .4), 0, .9), (part('horn_low', .1, 2.2, 1.5, .02, .8), .62, .9)))
one('flag_return', -12, lambda: mix((part('chord', .2, 2.0, 1.1, .01, .8), 0, .7), (part('shimmer', .05, 1.2, 1.2, .005, .5), 0, .5)))
one('flag_drop', -14, lambda: mix((part('cloth', 0, 1.0, .9, .01, .3), 0, .6), (hit('pipe', .03, .3, k=.8), .08, .6)))
one('flag_capture', -8, lambda: mix((part('horn', .1, 4.5, 1.33, .02, 2.0), 0, .9), (part('cheer', 0, 4.5, 1, .2, 2.0), .3, .5), (part('chord', .2, 3, 1, .01, 1.2), 0, .4)))
one('win', -8, lambda: mix((part('horn', .1, 7.5, 1.12, .03, 3.5), 0, .9), (part('cheer', 0, 8, 1, .3, 3.5), .6, .6), (part('chord', .1, 3.1, 1, .05, 1.2), 0, .5)))
one('lose', -10, lambda: mix((part('braam', .1, 4.2, .8, .05, 1), 0, .9), (part('horn_low', 4.3, 9, .8, .1, 2.5), 1.4, .6)))
one('start', -10, lambda: mix((part('horn', .1, 2.6, 1.33, .02, 1.2), 0, .8), (part('boom', .25, 2.2, 1.2, .002, 1.2), 0, .7)))
one('tick', -16, lambda: mix((hit('tap', .13, .2, k=.9), 0, .7), (hit('punch', 0, .2, k=.9, hi=1500), 0, .6)))
one('click', -19, lambda: hit('click', 0, .1)); one('hover', -27, lambda: hit('tap', .29, .08, k=1.7)); one('go', -13, lambda: mix((hit('accept', 0, .3, k=.9), 0, .7), (hit('cuts', 8.5, .5, k=1.05), 0, .5)))


# --- music: percussion played on the recordings, over one of the synth loops ---
def seq(bpm, beats, parts):
    """A loop of `beats` beats: parts are (sound, [beats it falls on], gain, side -1..1); tails run over the end into the start."""
    n = int(beats * 60 / bpm * SR); out = np.zeros((n, 2))
    for x, at, g, pan in parts:
        x = unit(x) * g; lr = np.stack([x * np.sqrt((1 - pan) / 2), x * np.sqrt((1 + pan) / 2)], 1)
        for b in at:
            i = (int(b * 60 / bpm * SR) + np.arange(len(x))) % n
            np.add.at(out, i, lr)
    return out


def bed(name, a, seconds, cross=3, lo=None, hi=None):
    x = loop(band(read(name, a, a + seconds + cross, mono=False), lo, hi), cross)
    return x[:int(seconds * SR)] / (np.sqrt((x ** 2).mean()) * 4 + 1e-9)


def fit(*xs):
    n = min(map(len, xs)); return sum(x[:n] for x in xs)


def battle():
    bpm, beats = 112, 192; bars = range(0, beats, 4)
    kick = mix((part('boom', .25, .9, 1.3, .001, .4, hi=220), 0, 1), (hit('punches', 2.2, .15, k=.7, hi=700), 0, .5)); low = part('boom2', .25, 1.5, 1.15, .001, .8, hi=300); snare = mix((hit('punches', .2, .22, k=1.1), 0, .8), (hit('metalhit', .09, .3, k=1.6, lo=900), 0, .25))
    hat, tick = hit('tap', .13, .06, k=1.8, lo=3000), hit('latch', 0, .06, k=1.6, lo=1500); clang = hit('pipe', .03, .35, k=.75); swell = part('horn_low', .15, 4.2, 1, .8, 2.0, hi=900)
    part_of = lambda b: int(b) // 64           # three parts of 64 beats: building up, half time, everything
    k = [b + o for b in bars for o in ((0, .75, 2.5), (0, 2.75), (0, .75, 1.5, 2.5))[part_of(b)]] + [b + 3.5 for b in bars if b % 16 == 12]
    s = [b + 1 for b in bars if part_of(b) != 1] + [b + 3 for b in bars if part_of(b) != 1] + [b + 2 for b in bars if part_of(b) == 1] + [b + 3.75 for b in bars if b % 8 == 4] + [b + 3.25 for b in bars if b >= 128 and b % 16 == 12]
    drums = seq(bpm, beats, [(kick, k, .62, 0), (low, [b for b in bars if b % 16 == 0], .7, 0), (snare, [x for x in s if x >= 16], .32, .1), (hat, [i / 2 for i in range(32, beats * 2) if part_of(i / 2) != 1 or i % 2], .1, -.35), (tick, [i / 4 for i in range(beats * 4) if i % 4 in (2, 3)], .12, .4), (clang, [b + 2.25 for b in bars if b % 8 == 4 or part_of(b) == 1], .14, -.5), (swell, [0, 32, 64, 80, 96, 112, 128, 160], .4, 0)])
    n = beats * 60 / bpm
    return fit(drums, np.tile(bed('reactor', 4, n / 3, lo=45, hi=1500), (4, 1)) * .55)


def title():
    bpm, beats = 72, 40; low = part('boom2', .25, 3.5, .9, .002, 2, hi=260); shim = part('spark', .2, 2.2, .7, .1, 1.2, lo=800); swell = part('horn', .1, 7, .75, 1.6, 3, hi=700)
    pulse = seq(bpm, beats, [(low, [0, 8, 16, 24, 32], .5, 0), (low, [1, 9, 17, 25, 33], .22, 0), (shim, [6, 22], .1, -.5), (shim, [14, 34], .1, .5), (swell, [16], .34, 0)])
    n = beats * 60 / bpm
    return fit(pulse, bed('mystic', 5, n, lo=50) * .8)


def two(*parts):
    """Lays loops over each other, the longest gives the length."""
    n = max(len(x) for x, _ in parts); return sum(np.tile(x / (np.sqrt((x ** 2).mean()) + 1e-9), (n // len(x) + 1, 1))[:n] * g for x, g in parts)


wind = lambda k=1., hi=None: loop(band(np.stack([pitch(c, k) for c in read('wind', 0, 7.4, mono=False).T], 1), 50, hi), 1.2)
LOOPS = {
    'lash': (-13, lambda: loop(mix((part('buzz', 1, 5, 1.05, 0, 0), 0, .8), (part('arcup', 2, 5.4, 1.1, 0, 0), 0, .45))[:int(3 * SR), None].repeat(2, 1), .4)),
    'fireball_fly': (-15, lambda: loop(mix((part('fire', 1, 4, 1.3, 0, 0), 0, .7), (part('jet', 2, 5, 1.2, 0, 0), 0, .6))[:int(2.2 * SR), None].repeat(2, 1), .4)),
    'amb_foundry': (-23, lambda: loop(band(read('factory', 0, 27, mono=False), 40, 5000), 3)),
    'amb_plaza': (-25, lambda: loop(read('bells', 8, 40, mono=False), 3)),
    'amb_cathedral': (-24, lambda: two((loop(read('drone', 4, 28, mono=False), 4), 1), (wind(.6, 700), .5))),
    'amb_skyruins': (-22, lambda: wind(1, 3500)),
    'amb_furnace': (-20, lambda: two((loop(band(read('industrial', 5, 30, mono=False), 35), 3), 1), (loop(read('fire', .2, 12, mono=False), 1.2), .5))),
    'amb_nyx': (-24, lambda: loop(read('astonish', 1.5, 18.5, mono=False), 3)),
    'amb_keeps': (-26, lambda: loop(read('meadow', 20, 47, mono=False), 3)),
    'amb_temples': (-26, lambda: loop(read('jungle', 2, 30, mono=False), 3)),
    'amb_neon': (-25, lambda: loop(read('rain', 10, 38, mono=False), 3)),
    'amb_necropolis': (-24, lambda: wind(.72, 2000)),
    'music_battle': (-15, battle),
    'music_title': (-16, title),
}


def level(x, db):
    m = x if x.ndim == 1 else x.mean(1)
    w = int(0.05 * SR)
    r = np.sqrt(np.convolve(m ** 2, np.ones(w) / w, 'valid').max() if len(m) > w else (m ** 2).mean())
    x = x * 10 ** (db / 20) / (r + 1e-9)
    return np.where(np.abs(x) < 0.8, x, np.sign(x) * (0.8 + 0.18 * np.tanh((np.abs(x) - 0.8) / 0.18)))


def write(name, x, rate):
    with tempfile.NamedTemporaryFile(suffix='.wav') as t:
        sf.write(t.name, x, SR, subtype='FLOAT')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', t.name, '-b:a', rate, OUT / f'{name}.mp3'], check=True)


if __name__ == '__main__':
    ROOT = Path(sys.argv[1])
    only = sys.argv[2:]
    OUT.mkdir(parents=True, exist_ok=True)
    j = HERE / 'src/sounds.json'
    meta = json.loads(j.read_text()) if j.exists() else {}
    for n, (db, f) in S.items():
        if only and n not in only: continue
        x = level(f(), db)
        write(n, x, '80k')
        meta[n] = {'len': round(len(x) / SR, 3)}
        print(n, meta[n], 'peak %.2f' % np.abs(x).max())
    for n, (db, f) in LOOPS.items():
        if only and n not in only: continue
        x = level(f(), db)
        p = int(PAD * SR)
        write(n, np.concatenate([x[-p:], x, x[:p]]), '112k' if n.startswith('music') else '72k')
        meta[n] = {'loop': round(len(x) / SR, 5)}
        print(n, meta[n], 'peak %.2f' % np.abs(x).max())
    j.write_text(json.dumps(meta, indent=1) + '\n')
