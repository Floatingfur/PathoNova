"""Three-dimensional stellar discs for the Qt OpenGL 2.1 compatibility canvas."""
import math
import numpy as np

from PyQt5.QtGui import (QColor, QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram,
                         QVector3D, QVector4D)

_VERTEX = """
#version 120
attribute vec4 orbit;        // local xyz and sprite diameter, in disc radii
attribute vec4 light;        // luminosity, stellar temperature, phase, diffuse flag
uniform vec4 viewport;       // 2 / width, 2 / height, device scale, elapsed time
uniform vec4 nucleus;        // Qt x, y, radius and opacity
uniform vec3 pigment;
uniform vec4 angles;         // spin, inclination, roll and phase
varying vec3 energy;
varying float dust;
mat2 turn(float a){
    float c=cos(a), s=sin(a);
    return mat2(c,s,-s,c);
}
void main(){
    vec3 p=orbit.xyz;
    float t=viewport.w;
    float d=length(p.xy);
    // Rotate the textured disc in its own plane, then incline its axis.
    // A small, bounded radial shear keeps the spiral arms coherent indefinitely.
    p.xy=turn(angles.x + .105*sin(t*.37 + d*4. + angles.w))*p.xy;
    p.yz=turn(angles.y)*p.yz;
    p.xy=turn(angles.z)*p.xy;
    float zoom=3.9/(3.9-p.z);
    vec2 uv=(nucleus.xy+p.xy*nucleus.z*zoom)*viewport.xy;
    gl_Position=vec4(uv.x-1.,1.-uv.y,-p.z*.38,1.);
    float desired=orbit.w*nucleus.z*zoom*viewport.z;
    gl_PointSize=max(1.25,desired);
    dust=light.w;
    float scintillation=1.+(1.-dust)*.18*sin(t*(.9+light.y)+light.z);
    vec3 blue=mix(vec3(.34,.20,1.),vec3(.77,.88,1.),light.y);
    vec3 color=mix(blue,pigment,.84-.40*light.y);
    // Pale silver knots and cooler, diffuse outer material.
    vec3 cloud=vec3(.45,.28,.96);
    color=mix(color,cloud,.23*dust*smoothstep(.16,.86,d));
    color=mix(color,vec3(1.,.92,.86),(1.-smoothstep(.03,.32,d))*.84);
    color=mix(color,vec3(.94,.97,1.),smoothstep(.77,1.,light.y)*.58);
    float flux=light.x*nucleus.w*scintillation*min(1.,desired*desired/1.56);
    flux*=.37+.88*cos(angles.y);
    energy=color*flux*(.98+.13*p.z);
}
"""
_FRAGMENT = """
#version 120
varying vec3 energy;
varying float dust;
void main(){
    vec2 v=gl_PointCoord*2.-1.;
    float r2=dot(v,v);
    float soft=exp(-r2*5.6);
    float halo=exp(-r2*2.8);
    float intensity=mix(soft*1.6+halo*.12,soft*.76+halo*.24,dust);
    gl_FragColor=vec4(energy*intensity,0.);
}
"""


def _galaxy(seed, arms):
    """Sample a flared disc, clumped star-forming arms and a spheroidal core."""
    rng = np.random.RandomState(seed)
    u, n = rng.uniform, rng.normal
    count = 5100
    particles = np.zeros((count, 8), dtype=np.float32)
    arm, field, core = 3700, 800, 600
    # Bias clumps toward the inner disc; logarithmic pitch is shared across arms.
    bins = 92
    group = rng.randint(bins, size=arm)
    radius = np.clip(u(.13,.96,bins)[group] + n(0,.046,arm), .08, 1.09)
    branch = rng.randint(arms, size=bins)[group]
    phase = branch * (math.tau/arms) + 3.93*np.log1p(5.08*radius)
    phase += .158*np.sin(12*radius+branch*2.9) + n(0,.123,bins)[group]
    phase += n(0,.137,arm) + n(0,.031,arm)/radius
    radius += n(0,.018,arm)
    x, y = radius*np.cos(phase), radius*np.sin(phase)
    particles[:arm,0] = x
    particles[:arm,1] = y
    particles[:arm,2] = n(0,.020+.023*radius,arm)
    # Some older stars are not bound to the visible density wave.
    points = rng.normal(size=(field,3))
    points[:,0:2] *= .417
    points[:,2] *= .078
    particles[arm:arm+field,:3] = points
    particles[-core:,:3] = n(0,1,(core,3)) * [.089,.089,.053]
    r = np.linalg.norm(particles[:,:3], axis=1)
    fog = u(0,1,count) < .53
    particles[:,3] = np.where(fog, u(.102,.249,count), u(.021,.071,count))
    diffuse = u(.018,.058,count)
    stellar = .118 + .74*u(0,1,count)**4
    particles[:,4] = np.where(fog,diffuse,stellar)*np.clip((1.15-r)*1.21,0,1)
    particles[arm:arm+field,4] *= .79
    haze = np.arange(arm,arm+field,3)
    particles[haze,3] = u(.30,.54,len(haze))
    particles[haze,4] = u(.005,.016,len(haze))*np.clip((1.28-r[haze])*1.5,0,1)
    particles[haze,7] = 1.
    particles[-core:,4] *= .28
    # A few bright knots with their own local ionized gas.
    for i in range(14):
        j = (i*131 + 23) % arm
        particles[j,3:6] = [.068,.80,.948]
        particles[j,7] = 0
        particles[j+1,:3] = particles[j,:3]
        particles[j+1,3:6] = [.195,.091,.914]
        particles[j+1,7] = 1
    particles[:,5] = u(0,1,count)
    particles[:,6] = u(0,math.tau,count)
    particles[:,7] = fog
    # Wider soft halo behind the core. No raster imagery or textures.
    particles[-3:] = [[0,0,0,1.95,.082,.13,0,1],
                      [0,0,0,.86,.19,.38,0,1],
                      [0,0,0,.35,.41,.96,0,1]]
    return particles


def _nucleus():
    rng=np.random.RandomState(9108)
    # A much larger tilted disc. Separate stellar associations and faint smooth dust.
    n=34800
    a=np.zeros((n,8),np.float32)
    r=np.clip(rng.beta(1.36,1.78,n),.012,1.05)
    angle=rng.randint(0,3,n)*(math.tau/3)+4.55*np.log1p(4.0*r)+rng.normal(0,.123,n)+rng.normal(0,.038,n)/r
    angle[::5]=rng.uniform(0,math.tau,len(angle[::5]))
    a[:,0]=r*np.cos(angle)
    a[:,1]=r*np.sin(angle)
    a[:,2]=rng.normal(0,.016+.021*r)
    a[:3200,:3]=rng.normal(0,1,(3200,3))*[.13,.13,.067]
    a[:,5:7]=rng.uniform([0.,0.],[1.,math.tau],(n,2))
    fog=rng.uniform(0.,1.,n)<.35
    a[:,7]=fog
    a[:,3]=np.where(fog,rng.uniform(.052,.179,n),rng.uniform(.004,.016,n))
    a[:,4]=np.where(fog,rng.uniform(.006,.022,n),rng.uniform(.13,.86,n))*np.clip(1.22-r,.05,1.)
    a[:3200,4]*=.49
    return a

class SpiralRenderer:
    """Instantiate with a current GL context, draw within beginNativePainting()."""
    def __init__(self):
        p = self.program = QOpenGLShaderProgram()
        for stage, source in ((QOpenGLShader.Vertex, _VERTEX),
                              (QOpenGLShader.Fragment, _FRAGMENT)):
            if not p.addShaderFromSourceCode(stage, source):
                raise RuntimeError(p.log())
        p.bindAttributeLocation('orbit', 0)
        p.bindAttributeLocation('light', 1)
        if not p.link():
            raise RuntimeError(p.log())
        self.buffer = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        if not self.buffer.create() or not self.buffer.bind():
            raise RuntimeError('Could not allocate the galaxy VBO')
        try:
            data = np.stack([_galaxy(81+31*i, 3+(i%2)) for i in range(7)])
            self.n_shapes, self.n_points = data.shape[:2]
            self.center_start=self.n_shapes*self.n_points
            data=np.concatenate([data.reshape(-1,8),_nucleus()])
            self.center_length=len(data)-self.center_start
            self.buffer.setUsagePattern(QOpenGLBuffer.StaticDraw)
            self.buffer.allocate(data.tobytes(), data.nbytes)
        finally:
            self.buffer.release()

    def draw(self, gl, w, h, dpi, seconds, items):
        if w <= 0 or h <= 0 or not items:
            return
        program = self.program
        active_program = gl.glGetIntegerv(0x8B8D)
        active_buffer = gl.glGetIntegerv(0x8894)
        gl.glPushAttrib(0x2000 | 0x4000 | 0x0002)  # enable, color-buffer, point
        gl.glPushClientAttrib(0x00000002)  # client vertex array state
        try:
            gl.glDisable(0x0B71)  # GL_DEPTH_TEST
            gl.glEnable(0x0BE2)   # GL_BLEND
            gl.glBlendEquation(0x8006)
            gl.glBlendFunc(1, 1)
            gl.glEnable(0x8642)   # GL_VERTEX_PROGRAM_POINT_SIZE
            gl.glEnable(0x8861)   # GL_POINT_SPRITE
            if not program.bind() or not self.buffer.bind():
                return
            for i in range(2):
                program.enableAttributeArray(i)
                program.setAttributeBuffer(i, 0x1406, 16*i, 4, 32)
            program.setUniformValue('viewport', QVector4D(2./w, 2./h, dpi, seconds))
            for i, (x, y, radius, color, alpha) in enumerate(items):
                if alpha <= .0001 or radius <= 0:
                    continue
                col = QColor(color)
                phase = i*2.39996
                spin = (seconds*(.24 + .022*(i%4)) + phase) % math.tau
                tilt = .69 + .17*math.sin(phase) + .115*math.sin(seconds*.27+phase)
                roll = -.42 + .62*math.sin(phase) + .10*math.sin(.23*seconds)
                if i==2:
                    tilt=1.185+.063*math.sin(seconds*.3)
                    roll=-.272+.045*math.cos(seconds*.18)
                    spin=.15*seconds
                program.setUniformValue('nucleus', QVector4D(x, y, radius, min(1.,alpha)))
                program.setUniformValue('angles', QVector4D(spin, tilt, roll, phase))
                program.setUniformValue('pigment', QVector3D(col.redF(), col.greenF(), col.blueF()))
                if i==2:gl.glDrawArrays(0,self.center_start,self.center_length)
                else:gl.glDrawArrays(0, (i%self.n_shapes)*self.n_points, self.n_points)
        finally:
            gl.glPopClientAttrib()
            gl.glBindBuffer(0x8892, active_buffer)
            gl.glUseProgram(active_program)
            gl.glPopAttrib()
