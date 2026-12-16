"""Local perspective star field with an OpenGL 2.1 shader and a Qt raster fallback."""
import math,os,random,time
from PyQt5.QtWidgets import QWidget,QOpenGLWidget
from PyQt5.QtGui import (QColor,QPainter,QPixmap,QPen,QLinearGradient,QOpenGLContext,QCursor,
    QOffscreenSurface,QOpenGLVersionProfile,QSurfaceFormat,QOpenGLShader,QOpenGLShaderProgram,
    QOpenGLBuffer,QMatrix4x4,QVector3D,QVector4D)
from PyQt5.QtCore import Qt,QPointF,QRectF,QTimer
from spiral_gl import SpiralRenderer
from star_art import halo

import numpy as np

VERT="""
#version 120
attribute vec4 star;
uniform mat4 camera;
uniform float seconds;
uniform float dpi;
varying vec3 tint;
void main(){
    gl_Position=camera*vec4(star.xyz,1.);
    float phase=star.w*32.76;
    float intensity=0.68+0.30*sin(seconds*(0.5+star.w)+phase);
    float radius=clamp((1.2+4.6*star.w*star.w)*3./gl_Position.w,1.0,8.);
    gl_PointSize=radius*dpi;
    tint=mix(vec3(.49,.75,1.),vec3(1.,.89,.66),pow(star.w,4.))*intensity;
}
"""
FRAG="""
#version 120
varying vec3 tint;
void main(){
    float x=length(gl_PointCoord-0.5)*2.;
    float brightness=exp(-x*x*6.0)+.16*exp(-x*x*1.8);
    gl_FragColor=vec4(tint*brightness,1.);
}
"""
def fmt():
    f=QSurfaceFormat()
    f.setVersion(2,1);f.setRenderableType(QSurfaceFormat.OpenGL)
    f.setSwapInterval(1);f.setSamples(2)
    return f
def context_info():
    if os.environ.get('SLICE_SOFTWARE_SKY')=='1':return ''
    try:
        ctx=QOpenGLContext();ctx.setFormat(fmt())
        if not ctx.create() or ctx.isOpenGLES():return ''
        s=QOffscreenSurface();s.setFormat(ctx.format());s.create()
        if not ctx.makeCurrent(s):return ''
        gl=ctx.versionFunctions(QOpenGLVersionProfile(fmt()))
        if gl is None:return ''
        gl.initializeOpenGLFunctions()
        renderer=str(gl.glGetString(0x1f01))
        ctx.doneCurrent();s.destroy()
        return renderer
    except Exception:return ''

class Field:
    def setup(self,owner):
        self.owner=owner
        self.spiral=None
        self.motion=True;self.elapsed=0.;self.eye=[0.,0.];self.camera=QMatrix4x4()
        self.timer=QTimer(self);self.timer.setTimerType(Qt.PreciseTimer);self.timer.timeout.connect(self.tick)
        self.begin=time.monotonic();self.program=None
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        rng=np.random.RandomState(414)
        z=rng.uniform(1.65,12.,4400)
        self.stars=np.ascontiguousarray(np.stack((rng.uniform(-1.20,1.20,len(z))*z,
            rng.uniform(-.49,.49,len(z))*z,-z,rng.uniform(.08,1,len(z))),1),np.float32)
    def tick(self):
        if not self.isVisible() or not self.motion:
            self.timer.stop();return
        now=time.monotonic()
        self.elapsed+=min(.08,now-self.begin)
        self.owner.advance(now)
        self.begin=now
        pos=self.mapFromGlobal(QCursor.pos())
        inside=self.rect().contains(pos)
        for i,(x,lim) in enumerate([(pos.x(),self.width()),(pos.y(),self.height())]):
            dest=(x/max(1,lim)-.5) if inside else 0
            self.eye[i]+=(dest-self.eye[i])*.095
        if self.isVisible():self.project();self.update()
    def project(self):
        w,h=self.width(),self.height()
        aspect=w/max(1,h)
        # A camera with a small lateral baseline keeps all navigation targets on screen.
        projection=QMatrix4x4();projection.perspective(48.,aspect,.1,25.)
        x=self.eye[0]*.28+.026*math.sin(self.elapsed*.23)
        y=-self.eye[1]*.16+.014*math.sin(self.elapsed*.29)
        projection.lookAt(QVector3D(x,y,0),QVector3D(x*.88,y*.88,-1),QVector3D(0,1,0))
        self.camera=projection
        nodes=[]
        for a,b,z in self.owner.coords:
            t=z*math.tan(math.radians(24))
            pos=projection*QVector4D((a*2-1)*aspect*t,(1-b*2)*t,-z,1)
            nodes.append(QPointF((1+pos.x()/pos.w())*w/2,(1-pos.y()/pos.w())*h/2))
        self.owner.place(nodes)
    def render_field(self,opengl):
        p=QPainter(self);p.setRenderHint(QPainter.SmoothPixmapTransform)
        w=self.width();h=self.height()
        self.owner.story.distant(p,w,h,self.elapsed)
        self.owner.story.orbits(p,w,h,self.elapsed,self.owner.positions)
        for i,(pt,spec) in enumerate(zip(self.owner.positions,self.owner.specs)):
            halo(p,pt.x(),pt.y()+43,106,'#030513',187)
        if opengl and self.program:
            p.beginNativePainting()
            gl=self.gl
            gl.glDisable(0x0B71)
            gl.glEnable(0x0BE2);gl.glBlendFunc(1,1)
            gl.glEnable(0x8642);gl.glEnable(0x8861)
            self.program.bind();self.buf.bind()
            self.program.setUniformValue('camera',self.camera)
            self.program.setUniformValue('seconds',float(self.elapsed))
            self.program.setUniformValue('dpi',float(self.devicePixelRatioF()))
            self.program.enableAttributeArray(0)
            self.program.setAttributeBuffer(0,0x1406,0,4,16)
            gl.glDrawArrays(0,0,len(self.stars))
            self.program.disableAttributeArray(0)
            self.buf.release();self.program.release()
            gl.glDisable(0x8861);gl.glDisable(0x8642);gl.glDisable(0x0BE2)
            if self.spiral:
                self.spiral.draw(gl,w,h,self.devicePixelRatioF(),self.elapsed,self.owner.galaxies())
            p.endNativePainting()
        else:
            p.setPen(QPen(QColor(204,224,255,157),1.3))
            pts=self.stars[:470].copy();pts[:,3]=1.
            a=pts@np.array(self.camera.copyDataTo(),np.float32).reshape(4,4).T
            loc=a[:,:2]/a[:,3,None]
            p.drawPoints([QPointF((x+1)*w*.5,(1-y)*h*.5) for x,y in loc])
        p.setRenderHint(QPainter.Antialiasing)
        # Occasionally a meteor crosses the far sky.
        t=self.elapsed%12.6
        if .35<t<2.05:
            u=(t-.35)/1.70
            x=(.77-u*.43)*w;y=(.02+u*.35)*h
            opacity=math.sin(math.pi*u)
            grad=QLinearGradient(x,y,x+w*.12,y-h*.098)
            grad.setColorAt(0,QColor(254,249,223,int(233*opacity)))
            grad.setColorAt(1,QColor(165,213,255,0))
            p.setPen(QPen(grad,1.4))
            p.drawLine(QPointF(x,y),QPointF(x+w*.12,y-h*.098))
        self.owner.draw_map(p,self.elapsed)
        p.end()

class GLField(QOpenGLWidget,Field):
    def __init__(self,owner):
        super().__init__(owner);self.setFormat(fmt());self.setup(owner)
        self.error=''
    def initializeGL(self):
        try:
            self.gl=self.context().versionFunctions(QOpenGLVersionProfile(fmt()))
            self.gl.initializeOpenGLFunctions()
            shader=QOpenGLShaderProgram(self)
            if not shader.addShaderFromSourceCode(QOpenGLShader.Vertex,VERT):raise ValueError(shader.log())
            if not shader.addShaderFromSourceCode(QOpenGLShader.Fragment,FRAG):raise ValueError(shader.log())
            shader.bindAttributeLocation('star',0)
            if not shader.link():raise ValueError(shader.log())
            self.buf=QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
            if not self.buf.create() or not self.buf.bind():raise ValueError('OpenGL vertex buffer')
            self.buf.allocate(self.stars.tobytes(),self.stars.nbytes);self.buf.release()
            self.program=shader
            try:
                self.spiral=SpiralRenderer()
            except Exception as e:
                self.error=str(e)
        except Exception as e:
            self.program=None;self.error=str(e)
    def paintGL(self):self.render_field(True)
class SoftwareField(QWidget,Field):
    def __init__(self,owner):
        super().__init__(owner);self.setup(owner)
    def paintEvent(self,e):self.render_field(False)
