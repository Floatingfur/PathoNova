"""Render the application's vector logo into a multi-size Windows icon."""
import sys,io
from pathlib import Path
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QBuffer,QIODevice
from PIL import Image
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'src'))
from star_art import star_icon
app=QApplication([])
buf=QBuffer();buf.open(QIODevice.WriteOnly)
assert star_icon(128).save(buf,'PNG')
Image.open(io.BytesIO(bytes(buf.data()))).save(root/'assets/star.ico',format='ICO',sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
