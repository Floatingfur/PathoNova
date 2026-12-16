"""Silent, local checks of the audio assets, Qt event timing and mute behaviour."""
import time
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import wave
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from PyQt5.QtCore import Qt, QPoint
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from study_app import CSS, Window
from star_audio import SoundBank
import star_audio

def wait_for(predicate, timeout=2.5):
    # A busy Windows test host can coalesce animation ticks. Verify event order
    # and the actual end state instead of assuming a frame arrives on a deadline.
    start = time.monotonic()
    while not predicate() and time.monotonic() - start < timeout:
        QTest.qWait(10)
    assert predicate(), 'Qt animation did not settle'
    return round(1000 * (time.monotonic() - start))


peaks = {}
for name in SoundBank.names:
    with wave.open(str(ROOT / 'assets' / 'sounds' / (name + '.wav')), 'rb') as wav:
        assert (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) == (2, 44100, 2)
        data = np.frombuffer(wav.readframes(wav.getnframes()), '<i2').reshape(-1, 2) / 32768.
        assert np.all(data[[0, -1]] == 0)
        peak = np.abs(data).max()
        assert .02 < peak < .17
        peaks[name] = round(20 * np.log10(peak), 2)
assert peaks['tap'] < peaks['tab'] < peaks['open'] < peaks['star0']
print('Peak dBFS', peaks, flush=True)

app = QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(CSS)
with TemporaryDirectory() as temp, patch.object(star_audio.QStandardPaths, 'writableLocation', return_value=temp), \
        patch.object(star_audio, 'QSoundEffect', None):
    # Test actual persisted state in an isolated location, including a missing backend.
    settings = SoundBank(app)
    assert settings.enabled and not settings.effects
    settings.toggle()
    second = SoundBank(app)
    assert not second.enabled
    second.toggle()
    second.play('tab')
    assert SoundBank(app).enabled

win = Window(False)
win.setAttribute(Qt.WA_DontShowOnScreen)
win.show()
home = win.home
bank = win.sound
cues = []
bank.triggered.connect(cues.append)
QTest.qWait(550)
if bank.effects:
    assert set(bank.ready()) == set(bank.names)
    assert all(fx.isMuted() and fx.volume() == 0. for fx in bank.effects.values())
assert not cues
star = home.stars[0]
hit = QPoint(42, 32)
pos = star.mapToParent(hit)
QTest.mouseClick(star, Qt.LeftButton, pos=hit)
assert home.contact.toPoint() == pos and cues == ['star0']
QTest.qWait(100)
assert cues == ['star0']
for _ in range(100):
    if win.reveal is not None:
        break
    QTest.qWait(20)
assert win.reveal is not None and cues == ['star0', 'open']
wait_for(lambda: win.reveal is None)
assert win.reveal is None and not home.scene.timer.isActive()
QTest.mouseClick(win.gross.pair, Qt.LeftButton)
assert win.stack.currentWidget() is win.micro and cues[-1] == 'tab'
assert win.ripple.isVisible() and win.ripple.testAttribute(Qt.WA_TransparentForMouseEvents)
assert win.ripple.anim.duration() == 350
print('ripple finish (ms)', wait_for(win.ripple.isHidden, 1.2), flush=True)
assert win.ripple.anim.currentTime() == win.ripple.anim.duration()
win.micro.reveal.click()
assert cues[-1] == 'tap'
win.sound_button.click()
assert not bank.enabled and home.sound_button.text() == win.sound_button.text()
assert not any(fx.isPlaying() for fx in bank.effects.values())
count = len(cues)
win.start_button.click()
assert home.returned is not None
home.motion.click()
home.stars[2].click()
assert len(cues) == count and win.stack.currentWidget() is win.single
assert not win.ripple.isVisible() and win.reveal is None
app.setActiveWindow(win)
QTest.keyClick(win, Qt.Key_M, Qt.ControlModifier)
assert bank.enabled and cues[-1] == 'tab'
assert win.sound_button.text() == home.sound_button.text()
win.start_button.click()
home.motion.click()
QTest.qWait(610)
home.stars[1].click()
assert cues[-1] == 'star1'
win.sound.toggle()
count = len(cues)
wait_for(lambda: home.flight is None and win.reveal is None, 4.)
assert len(cues) == count and win.stack.currentWidget() is win.micro
win.sound.toggle()
win.start_button.click()
assert cues[-1] == 'home'
win.close()
app.processEvents()
print('OK', cues)
