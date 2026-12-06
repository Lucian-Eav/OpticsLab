"""Three optical benches for resolution, a two-lens 4f relay, and reflection spectroscopy."""
import numpy as np

from ..experiments.imaging_studio import (
    CURSORS, D_NM, FP, NOISE_CENTRE, ORDER_PITCH, focus_window, fourier_mask,
)

Z = 1.35
METAL = '#b5bec1'


def handle(s, key, point, scale, label):
    s.part('marker', point, label, radius=.047, tone='#dfdfdf')
    s.scene.setdefault('handles', []).append((key, tuple(point), tuple(scale)))


def circle(s, x, y, z, radius, color=METAL, width=1.7):
    t = np.linspace(0, 2*np.pi, 65)
    s.path(np.column_stack((np.full_like(t,x), y+radius*np.cos(t), z+radius*np.sin(t))), color, width=width)


def imagequality(s, v, result):
    source = (-3.12,0,Z)
    target = (-1.86,0,Z)
    lens = (.03,0,Z)
    camera = (2.35+.029*v['defocus'],0,Z)
    radius = .24+.71*v['na']
    s.part('source', source, '非相干照明')
    s.beam(source, target, radius=.09, spread=.24)
    s.part('sample', target, ('双星物面','三线靶','正弦靶')[int(v['target'])], length=.06, width=.95,height=.82)
    if v['target'] == 0:
        for sign in (-1,1):
            point = (target[0]+.055, sign*.045*v['separation'],Z)
            s.part('marker',point, radius=.035, tone='#ffffff' if sign<0 else '#c7b687')
        handle(s,'separation',point,(0,.045,0),'伴星')
    else:
        for k in range(-3,4):
            lateral = .08*k
            s.path([(target[0]+.045,lateral,Z-.23),(target[0]+.045,lateral,Z+.23)], '#dfdfdf', width=2)
    s.part('lens', lens, '可调孔径物镜',radius=radius)
    circle(s,lens[0]-.09,0,Z,radius)
    handle(s,'na',(lens[0]-.10,-radius,Z),(0,-.71,0),'孔径边缘')
    for sign in (-1, 1):
        marginal = (lens[0],sign*radius*.87,Z)
        s.beam(target,marginal,.48,radius=.022)
        s.beam(marginal,(2.35,0,Z),.48,radius=.022)
    s.beam(lens, camera,.27,radius=.035)
    s.screen(camera,result.panels[0],'平移像面',width=1.68,height=1.68)
    handle(s,'defocus',(camera[0]-.06,-.76,Z-.74),(.029,0,0),'轴向调焦')
    return '拖动物镜边缘改变 NA，沿导轨拖动像面比较合焦和离焦。双星、靶线及像面位移作了放大显示。'


def fourierbench(s,v,result):
    s.colour = '#64df48'
    s.scene.update(beam_color=s.colour, wavelength=532.)
    x1,x2 = -1.23,1.23
    src, obj, lens1, lens2, end = [(x,0,Z) for x in (-3.21,2*x1,x1,x2,2*x2)]
    s.part('laser',src,'532 nm 激光')
    s.part('grating' if not v['object'] else 'sample',obj,'物面片',length=.06,width=.83,height=.84,count=11,gap=.054)
    s.part('lens',lens1,'第一透镜',radius=.43)
    s.part('lens',lens2,'第二透镜',radius=.43)
    s.screen(end,result.panels[0],'4f 像面',width=1.40,height=1.40)
    s.beam(src,obj,radius=.045,spread=.19)
    s.beam(obj,lens1,.64,radius=.18,spread=.30)
    s.beam(lens2,end,.45,radius=.30,spread=.18)
    # Map the labelled physical frequency plane to its upright frame.
    scale = .43
    lo,hi = -.85,.85
    s.path([(0,lo,Z+lo),(0,hi,Z+lo),(0,hi,Z+hi),(0,lo,Z+hi),(0,lo,Z+lo)],METAL,width=2)
    s.part('marker',(0,hi,Z+hi),'公共焦面',radius=.035,tone=METAL)
    if v['object']:
        x_noise, y_noise = NOISE_CENTRE
        coordinates = ((0.,0.), (x_noise,y_noise), (-x_noise,-y_noise))
    else:
        coordinates = [(k*ORDER_PITCH,0.) for k in range(-4,5)]
    mask = fourier_mask(v)
    for px,py in coordinates:
        spot = (0,-scale*px,Z+scale*py)
        s.part('marker',spot,radius=.036 if px==0 else .023,tone='#68dc59')
        s.beam(lens1,spot,.25,radius=.011)
        if mask[np.argmin(abs(FP-py)),np.argmin(abs(FP-px))]:
            s.beam(spot,lens2,.20,radius=.011)
    mode = int(v['mask'])
    if mode in (1,2,3):
        y,z = -v['mask_x']*scale,Z+v['mask_y']*scale
        r = scale*v['radius']
        for sign in ((1,-1) if mode==3 else (1,)):
            cy,cz = sign*y,Z+sign*(z-Z)
            circle(s,.035,cy,cz,r,'#f4f4f4',2.1)
            if mode!=1:
                # Filled blocker sketched by chords on the foreground side of the spectrum.
                for height in np.linspace(-.92,.92,13):
                    half = r*np.sqrt(1-height**2)
                    s.path([(.038,cy-half,cz+r*height),(.038,cy+half,cz+r*height)],'#939ca1',width=2.2)
            else:
                for angle in np.linspace(0,2*np.pi,9)[:-1]:
                    dy,dz = np.cos(angle),np.sin(angle)
                    s.path([(.035,cy+r*dy,cz+r*dz),(.035,cy+(r+.07)*dy,cz+(r+.07)*dz)],METAL,width=2)
        s.path([(.035,y,z),(.035,y+.20,z),(.035,y+.20,z+.14)],METAL,width=1.2)
        handle(s,'mask_x',(.035,y,z),(0,-scale,0),'横移滤片')
        handle(s,'mask_y',(.035,y+.20,z+.14),(0,0,scale),'升降滤片')
    elif mode>=4:
        for k in range(-5,6):
            if k%2 != mode-4:
                y = -scale*k*ORDER_PITCH
                s.path([(.04,y,Z-.76),(.04,y,Z+.76)],'#a8afb1',width=4.5)
    return '两透镜等焦距且相距 2f。选择可移动滤片，在公共焦面拖动横移或升降手柄，也可直接在定量频谱图上点选。'


def gratingspec(s,v,result):
    grating = np.array([1.24,0,Z])
    alpha = np.radians(v['incidence'])
    beta = np.arcsin(v['order']*.5893/(D_NM/1000)-np.sin(alpha))
    # Viewed from the grating, angles of incoming source and camera are positive
    # from the same normal (the reflection-grating plus-sign convention).
    incident_arm = np.array([-np.cos(alpha), np.sin(alpha),0])
    outgoing_arm = np.array([-np.cos(beta), np.sin(beta),0])
    source = grating+3.75*incident_arm
    receiver = grating+2.74*outgoing_arm
    s.part('source',source,'双标线灯' if v['cursor']<2 else '未知线灯',yaw=-v['incidence'])
    slit = grating+3.04*incident_arm
    coll = grating+2.38*incident_arm
    s.part('slit',slit,'入射狭缝',count=1,width=.70,height=.72,yaw=-v['incidence'])
    s.part('lens',coll,'准直镜',radius=.25,yaw=-v['incidence'])
    s.part('grating',grating,'反射光栅',width=1.31,height=1.12,count=24,gap=.035)
    s.beam(source,slit,.8,radius=.035)
    s.beam(slit,coll,.8,radius=.035)
    s.beam(coll,grating,.8,radius=.10)
    camlens = grating+1.54*outgoing_arm
    s.part('lens',camlens,'摄谱镜',radius=.31,yaw=180-np.degrees(beta))
    s.beam(grating,camlens,.65,radius=.11)
    s.beam(camlens,receiver,.50,radius=.10,spread=.20)
    s.screen(receiver,result.panels[0],'探测器刻度',yaw=180-np.degrees(beta),width=1.15,height=.48)
    npoint = (grating[0]-.08,-.10-.00010*v['grooves'],Z+.51)
    handle(s,'grooves',npoint,(0,-.00010,0),'照明宽度')
    handle(s,'blaze',(grating[0]+.15,.64,Z-.32+.014*v['blaze']),(0,0,.014),'刻面角')
    # The camera tracks the order. Its transverse tick direction is normal to its optical arm.
    key = CURSORS[int(v['cursor'])]
    ulo,uhi = focus_window(v,v['cursor']<2)
    if ulo <= v[key] <= uhi:
        transverse = np.array([np.sin(beta),np.cos(beta),0])
        value = receiver + transverse*(v[key]-(ulo+uhi)/2)*1.15/(uhi-ulo)
        handle(s,key,value+(0,0,-.25),transverse*1.15/(uhi-ulo),'谱线游标')
    return '反射光栅返回的选定级次由摄谱镜成像。拖动刻线照明宽度或刻面角，谱线位置用二维相机和定量曲线精确读出。'


SCENES = {'imagequality':imagequality,'fourierbench':fourierbench,'gratingspec':gratingspec}
