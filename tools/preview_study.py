"""Render real Qt widgets at a fixed frame rate. Mix the UI's cues at their event frames."""
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PyQt5.QtCore import QEvent, QSize, Qt
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from study_app import CSS, Window

FPS, RATE = 30, 44100
FFMPEG = shutil.which('ffmpeg')
OUT = ROOT / 'runs/gross_v21/星系音效演示.mp4'
app = QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(CSS)
win = Window(False)
win.setAttribute(Qt.WA_DontShowOnScreen)
win.resize(1280, 800)
win.show()
home = win.home
field = home.scene
field.timer.stop()
app.processEvents()
assert field.spiral
frames = 0
cues = []
win.sound.triggered.connect(lambda cue: cues.append((frames, cue)))


def frame(n=1):
    global frames
    # processEvents alone does not deliver DeferredDelete in a manual loop.
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    image = win.grab().toImage().convertToFormat(QImage.Format_ARGB32)
    assert image.size() == QSize(1280, 800)
    data = image.constBits().asstring(image.byteCount())
    for _ in range(n):
        writer.stdin.write(data)
    frames += n


def sky(n, target=None):
    elapsed = field.elapsed
    for k in range(n):
        t = frames / FPS
        field.elapsed = elapsed + (k+1) / FPS
        field.eye = [.28 * math.sin(t), -.26 * math.cos(t)]
        if target is not None and k == n - 12:
            home.stars[target].hovered = True
        if home.flight is not None:
            home.flight_time = k / FPS / .40
        field.project()
        field.update()
        frame()


def visit(target):
    home.stars[target].click()
    sky(15)
    home.advance(home.started + 1)
    overlay = win.reveal
    overlay.anim.pause()
    for n in range(10):
        overlay.anim.setCurrentTime(round(n * 1000 / FPS))
        frame()
    overlay.anim.stop()
    overlay.done()


def click(button):
    button.click()
    ripple = win.ripple
    ripple.anim.pause()
    for n in range(11):
        ripple.anim.setCurrentTime(round(n * 1000 / FPS))
        frame()
    ripple.anim.stop()
    ripple.hide()


def back():
    win.start_button.click()
    field.timer.stop()


def soundtrack(path):
    track = np.zeros((frames * RATE // FPS, 2), dtype=np.float64)
    for position, name in cues:
        with wave.open(str(ROOT / 'assets' / 'sounds' / (name + '.wav')), 'rb') as sound:
            assert sound.getframerate() == RATE and sound.getnchannels() == 2
            pcm = np.frombuffer(sound.readframes(sound.getnframes()), '<i2').reshape(-1, 2)
        start = position * RATE // FPS
        track[start:start+len(pcm)] += pcm
    assert np.abs(track).max() < 32767
    with wave.open(str(path), 'wb') as sound:
        sound.setparams((2, 2, RATE, 0, 'NONE', ''))
        sound.writeframes(track.astype('<i2').tobytes())


with tempfile.TemporaryDirectory(dir=str(ROOT / 'work')) as temp:
    video = Path(temp) / 'frames.mp4'
    audio = Path(temp) / 'cues.wav'
    with subprocess.Popen([FFMPEG, '-v', 'error', '-y', '-f', 'rawvideo',
                           '-pix_fmt', 'bgra', '-s', '1280x800', '-r', str(FPS), '-i', '-',
                           '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-threads', '2',
                           '-preset', 'veryfast', '-crf', '16', str(video)],
                          stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW) as writer:
        sky(42, 0)
        visit(0)
        frame(33)
        click(win.gross.next)
        frame(24)
        click(win.gross.pair)
        frame(36)
        back()
        sky(74, 2)
        visit(2)
        frame(46)
        back()
        sky(74)
        writer.stdin.close()
        assert writer.wait() == 0
    print('frame / cue', cues, flush=True)
    assert [name for _, name in cues] == ['star0', 'open', 'tap', 'tab', 'home', 'star2', 'open', 'home']
    soundtrack(audio)
    subprocess.run([FFMPEG, '-v', 'error', '-y', '-i', str(video), '-i', str(audio),
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart',
                    str(OUT)], check=True, creationflags=subprocess.CREATE_NO_WINDOW)
print(OUT)
win.close()
