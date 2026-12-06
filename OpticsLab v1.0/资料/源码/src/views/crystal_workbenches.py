"""Mounted crystal sections and moving polarization rays in the native scene."""
import numpy as np

from ..experiments.crystal_workshop import (
    CALCITE_X, CALCITE_Y, PRISM_X, PRISM_NAMES, input_powers, object_light,
    prism_geometry, slab_geometry, slab_powers,
)
from ..model import panel


HEIGHT = 1.25
O_RAY, E_RAY, K_ARROW, AXIS_TONE = '#f9c663', '#75dbe4', '#b2b6ee', '#bbc7c3'


def _handle(s, key, point, derivative, label):
    s.scene.setdefault('handles', []).append((key, tuple(point), tuple(derivative)))
    s.part('marker', point, label, radius=.045, tone=AXIS_TONE)


def _rotation_handle(s, key, degrees, position, radius, label):
    angle = np.deg2rad(degrees)
    point = (position,-radius*np.cos(angle),HEIGHT+radius*np.sin(angle))
    derivative = np.array((0,radius*np.sin(angle),radius*np.cos(angle)))*np.pi/180
    _handle(s,key,point,derivative,label)


def _arrow(s, start, end, color, width=1.6):
    start, end = np.asarray(start), np.asarray(end)
    delta = end-start
    norm = np.linalg.norm(delta)
    if norm < .001:
        return
    direction = delta/norm
    side = np.cross(direction, (0.,0.,1.))
    if np.linalg.norm(side)<.01:
        side = np.cross(direction, (0.,1.,0.))
    side /= np.linalg.norm(side)
    head = min(.10, norm*.23)
    s.path([start,end],color,width=width)
    s.path([end-head*direction+.4*head*side,end,end-head*direction-.4*head*side],
           color,width=width)


def _crystal_outline(s, entry, exit_pos, angle):
    # A cut square is visible within the retaining rings even in observation mode.
    cos, sin = np.cos(angle), np.sin(angle)
    corners = [(-.34,-.34), (.34,-.34), (.34,.34), (-.34,.34)]
    rings = []
    for position in (entry, exit_pos):
        points = [(position, -u*cos+w*sin, HEIGHT+u*sin+w*cos) for u,w in corners]
        s.path(points+[points[0]], AXIS_TONE, width=1.2)
        rings.append(points)
    for a,b in zip(*rings):
        s.path([a,b],AXIS_TONE,width=1.0)


def calcite(s, v, r):
    g = slab_geometry(v)
    phi = np.deg2rad(v['rotation'])
    entry, exit_pos = -.82, -.82+.22+.50*v['thickness']
    middle = (entry+exit_pos)/2
    analyzer, screen, width = 1.15, 2.86, 2.38
    scale = width/np.ptp(CALCITE_X)
    at = lambda z, u=0, w=0: (z, -scale*u, HEIGHT+scale*w)
    mode = int(v['target'])
    s.part('source', -3.27, '钠黄光源', radius=.16)
    if mode < 2:
        x,y = np.linspace(-80,80,129),np.linspace(-80,80,129)
        chart = panel(object_light(mode,x[None,:],y[:,None]), '靶', x, y)
        s.screen(-2.52,chart,('背照铅笔','亮点靶')[mode],width=.78,height=.78)
    else:
        s.part('slit', -2.51, '限束孔', width=.75, height=.75, opening=.04, count=1)
    s.part('lens', -1.75,'准直物镜',radius=.27)
    s.part('waveplate', entry,'方解石旋转座',angle=180-v['rotation'],radius=.53)
    s.part('waveplate', exit_pos,'',angle=180-v['rotation'],radius=.53)
    _crystal_outline(s,entry,exit_pos,phi)
    # A tangent handle turns the graduated mount about the longitudinal axis.
    _rotation_handle(s,'rotation',v['rotation'],entry,.56,'晶片转环')
    _handle(s,'thickness',(exit_pos,.51,HEIGHT-.28),(.50,0,0),'厚度标尺')
    if v['analyzer']:
        s.part('polarizer',analyzer,'检偏器',angle=180-v['alpha'],radius=.80)
        _rotation_handle(s,'alpha',v['alpha'],analyzer,.82,'检偏转环')
    s.screen(screen,r.panels[0],'显微投影屏',width=width,height=width*np.ptp(CALCITE_Y)/np.ptp(CALCITE_X))
    if v['paths']:
        s.beam(at(-3.16),at(entry),radius=.023)
        k_tip = np.array([exit_pos+.37, 0, HEIGHT+.41])
        _arrow(s,(entry,0,HEIGHT+.41),k_tip,K_ARROW)
        s.part('marker',k_tip,'k · 波面法线',radius=.026,tone=K_ARROW)
        # Normals to all these transverse wavefronts remain parallel to k.
        for z in np.linspace(entry,exit_pos,4):
            s.path([(z,-.28,HEIGHT-.26),(z,.28,HEIGHT-.26),(z,.28,HEIGHT+.26),
                    (z,-.28,HEIGHT+.26),(z,-.28,HEIGHT-.26)],K_ARROW,power=.65,width=.8)
        theta = np.deg2rad(g.theta)
        axis = np.array((np.cos(theta),-np.sin(theta)*np.cos(phi),np.sin(theta)*np.sin(phi)))
        centre = np.array((middle,0,HEIGHT))
        _arrow(s,centre-.47*axis,centre+.47*axis,AXIS_TONE)
        s.part('marker',centre+.47*axis,'晶体光轴',radius=.022,tone=AXIS_TONE)
        for powers, u, w, color in zip(slab_powers(v), (0,g.dx), (0,g.dy), (O_RAY,E_RAY)):
            split = analyzer if v['analyzer'] else screen-.04
            s.beam(at(entry),at(exit_pos,u,w),.5,color=color,radius=.012)
            s.beam(at(exit_pos,u,w),at(split,u,w),.5,color=color,radius=.012)
            if v['analyzer']:
                s.beam(at(split,u,w),at(screen-.04,u,w),powers,color=color,radius=.012)
        s.part('marker',at(exit_pos,g.dx,g.dy),'e 能流 S',radius=.023,tone=E_RAY)
        return '黄为 o 光，青为 e 光。横向走离已放大，出晶片后两束平行。紫色框为波面，箭头 k 沿其法线。屏上两像保持同一曝光。'
    return '先在屏上找铅笔尖或亮点，转动刻度环并插入检偏器。选择“显示光线、k 与波面”可以查看晶片内部。'


def _halves(kind, incidence):
    # Keep both right triangles intact when the interface tilt changes.
    # Axial scale of the small-angle splitter cutaway is enlarged for legibility.
    slope = np.tan(np.deg2rad(incidence))
    length, width = (.76,.76/slope) if kind==0 else (2.2*slope,.63)
    left = np.array([[-length,-width],[length,width],[-length,width]])
    right = np.array([[-length,-width],[length,-width],[length,width]])
    return (left,right), length, width


def prisms(s, v, r):
    g = prism_geometry(v)
    kind = int(v['prism'])
    exploded = bool(v['dissect'])
    centre = -.37
    screen = .96+.0069*v['z']
    width = 3.02
    scale = width/np.ptp(PRISM_X)
    at = lambda z, x=0: (z, -x*scale, HEIGHT)
    s.part('laser', -3.25, '589.3 nm 准直源')
    s.part('polarizer', -2.26,'入射起偏器',radius=.36,angle=180-v['input_angle'])
    _rotation_handle(s,'input_angle',v['input_angle'],-2.26,.39,'起偏转环')
    s.beam(at(-3.01),at(-2.26),radius=.028)
    halves, length, half_width = _halves(kind,g.incidence)
    s.beam(at(-2.20),at(centre-length),radius=.024)
    axes = ((0,0,1),(0,0,1)) if kind==0 else (((0,1,0) if kind==1 else (1,0,0)),(0,0,1))
    for idx,(polygon,axis) in enumerate(zip(halves,axes)):
        shift = (-.35 if idx==0 else .35) if exploded else 0.
        offset = np.array([centre+shift,0,HEIGHT+(.48 if exploded and idx==1 else 0.)])
        s.part('prism',offset,('晶块 Ⅰ','晶块 Ⅱ')[idx] if exploded else (PRISM_NAMES[kind] if idx==0 else ''),
               polygon=polygon, height=.72, tone=('#a2d9dd','#c9b6db')[idx])
        if exploded:
            cx,cy = polygon.mean(axis=0)
            start = offset+np.array((cx,cy,.26))
            tip = start+.44*np.array(axis)
            _arrow(s,start-.12*np.array(axis),tip,AXIS_TONE)
            s.part('marker',tip,'光轴 '+('Ⅰ','Ⅱ')[idx],radius=.023,tone=AXIS_TONE)
    s.screen(screen,r.panels[0],'前向定标屏',width=width,height=width*26/70)
    _handle(s,'z',(screen,width/2+.05,HEIGHT-.50),(.0069,0,0),'移动屏')
    for key,sign in (('ax',1),('bx',-1)):
        point = (screen-.07,-v[key]*scale,HEIGHT+sign*.53)
        _handle(s,key,point,(0,-scale,0),'游标 '+key[0].upper())
    if exploded:
        return '两块晶体分开供观察，箭头表示各自光轴。屏上保留装合时的数值图像。切回“装合”可循着入射光查看前向与拒斥路径。'
    pp,ps = input_powers(v['input_angle'])
    exit_pos = centre+length
    if kind == 0:
        # Bulk Poynting reflection at the sloping cement boundary. The ray hits
        # a black side wall or its bevel instead of arriving at the forward screen.
        a = np.deg2rad(g.incidence)
        dx,dy = -np.cos(2*a), np.sin(2*a)
        reflected_length = min(length/max(dx,1e-6),half_width/max(dy,1e-6))
        hit = (centre+reflected_length*dx,reflected_length*dy,HEIGHT)
        s.part('marker',hit,'黑化吸光侧壁',radius=.095,tone='#474951')
        s.beam(at(centre-length),at(centre),1,radius=.026)
        s.beam(at(centre),hit,1-(pp*g.forward[0]+ps*g.forward[1]),radius=.027,color=O_RAY)
        s.beam(at(centre),at(screen-.04),pp*g.forward[0]+ps*g.forward[1],radius=.021,color=E_RAY)
        return '两块方解石光轴平行。黄色侧路落在黑化壁，青色前向光到达标尺。改变胶面角跨过 o 光临界角，可比较屏上剩余功率。'
    s.beam(at(centre-length),at(centre),1,radius=.024)
    for power,beta,internal,color in zip((pp,ps),g.out_deg,g.inside_deg,(O_RAY,E_RAY)):
        if power < 1e-10:
            continue
        # Internal deflections are a magnified cutaway; the detector is a thin-
        # element model with a common angular origin at the exit reference plane.
        inner_y = -length*np.tan(np.deg2rad(internal))
        boundary = (exit_pos,inner_y,HEIGHT)
        target = at(screen-.04,v['z']*np.tan(np.deg2rad(beta)))
        s.beam(at(centre),boundary,power,color=color,radius=.017)
        s.beam(boundary,target,power,color=color,radius=.019)
    return '黄为 p 通道，青为 s 通道。横向偏折放大显示。将屏距加倍后分别测两斑位置，可用各自的斜率求两束的真实夹角。'


SCENES = {'calcite':calcite, 'prisms':prisms}
