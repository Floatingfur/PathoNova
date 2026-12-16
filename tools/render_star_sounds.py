"""Generate the star map's stereo PCM cues from oscillators, with no samples."""
from pathlib import Path
import math
import wave

import numpy as np

RATE = 44100
DEST = Path(__file__).resolve().parents[1] / 'assets' / 'sounds'
# D major pentatonic. Map position gently biases the first note in stereo.
STARS = [(62, -.30), (69, .30), (66, 0.), (71, .19),
         (64, -.19), (74, -.38), (76, .38)]


def blank(seconds):
    return np.zeros((round(RATE * seconds), 2))


def pan(signal, position):
    a = (position + 1.) * math.pi / 4
    return signal[:, None] * np.array([math.cos(a), math.sin(a)])


def note(bus, start, midi, gain, decay, position=0., attack=.011, pad=False):
    """Damped glass tine with a soft felt strike, or a slower bowed halo."""
    target = bus[round(start * RATE):]
    t = np.arange(len(target)) / RATE
    f = 440 * 2 ** ((midi - 69) / 12.)
    phase = math.tau * f * t
    env = (1 - np.exp(-t / attack)) ** 2 * np.exp(-t / decay)
    if pad:
        # Diffuse, slowly beating body. The fundamental stays centred.
        for ratio, offset in ((.996, -.55), (1.004, .55)):
            v = np.sin(phase * ratio + .19 * np.sin(t * 4.))
            target += pan(.48 * gain * env * v, offset)
        return
    voice = np.sin(phase + .22 * np.exp(-t / .055) * np.sin(2 * phase))
    for ratio, level, lifetime in [(2.001, .25, .55), (3.004, .095, .32),
                                    (4.09, .045, .13), (6.18, .019, .09)]:
        voice += level * np.sin(phase * ratio) * np.exp(-t / (lifetime * decay))
    target += pan(gain * env * voice, position)


def render(name, bus, peak):
    # Short stereo reflections. Blend delayed copies before the final fade
    # to keep every clip (including the low-volume taps) silent at both ends.
    dry = bus.copy()
    for delay, gain in [(31, .12), (47, .097), (83, .081), (137, .067),
                        (193, .048), (269, .038), (353, .026), (449, .015)]:
        n = round(delay * RATE / 1000)
        if n < len(bus):
            bus[n:] += dry[:-n, ::-1] * gain
    n = min(round(RATE * .32), len(bus) // 3)
    bus[-n:] *= np.cos(np.linspace(0., math.pi / 2., n))[:, None] ** 2
    bus *= peak / np.max(np.abs(bus))
    pcm = np.rint(bus * 32767).astype('<i2')
    with wave.open(str(DEST / (name + '.wav')), 'wb') as sound:
        sound.setparams((2, 2, RATE, 0, 'NONE', ''))
        sound.writeframes(pcm.tobytes())


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    for i, (midi, pos) in enumerate(STARS):
        clip = blank(1.72)
        note(clip, 0., midi, 1., .32, pos)
        note(clip, .038, midi - 12, .54, .41, attack=.06, pad=True)
        note(clip, .146, midi + 12, .16, .21, pos * .5, .024)
        note(clip, .217, 69, .25, .29, attack=.075, pad=True)
        render('star%d' % i, clip, .158)

    # This starts at the actual reveal, even on a slower graphics card.
    clip = blank(1.9)
    note(clip, 0., 74, .60, .32, .09, .024)
    note(clip, .098, 81, .19, .23, -.14, .032)
    note(clip, 0., 57, .6, .4, attack=.083, pad=True)
    note(clip, .046, 62, .52, .46, attack=.094, pad=True)
    render('open', clip, .100)

    clip = blank(2.27)
    note(clip, 0., 69, .83, .36, .14, .021)
    note(clip, .152, 66, .56, .36, -.12, .024)
    note(clip, .327, 62, .42, .46, 0., .023)
    note(clip, 0., 50, .84, .54, attack=.092, pad=True)
    render('home', clip, .124)

    for name, midi, length, peak in [('tap', 66, .36, .062), ('tab', 69, .56, .081)]:
        clip = blank(length)
        note(clip, 0., midi, .9, length * .143, attack=.005)
        note(clip, .008, midi - 12, .57, length * .19, attack=.007)
        render(name, clip, peak)


if __name__ == '__main__':
    main()
