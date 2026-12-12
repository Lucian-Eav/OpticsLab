"""Compact three-dimensional scenes for Pack-2A."""

def _scene(s,v,r,kind,label):
    s.part('laser' if kind in ('cell','sample') else 'source',-2.8,'光源')
    s.part(kind,0,label)
    s.beam(-2.8,0)
    s.screen(2.8,r.panels[0],'物理观测屏')
    return '屏面显示当前专用物理模型的第一面板。'

def beer_lambert(s,v,r): return _scene(s,v,r,'cell','吸收比色皿')
def drude_metal(s,v,r): return _scene(s,v,r,'sample','金属表面')
def rabi_saturation(s,v,r): return _scene(s,v,r,'cell','二能级原子样品')
def mie_scattering(s,v,r): return _scene(s,v,r,'sample','介电微球')
def blackbody_planck(s,v,r): return _scene(s,v,r,'source','黑体腔')
def photoelectric(s,v,r): return _scene(s,v,r,'sample','光电阴极')
def spr_kretschmann(s,v,r):
    s.part('prism',-0.8,'SF10 棱镜'); s.part('sample',0,'金膜/分析物', width=1.4, height=1.15); s.beam(-2.8,-0.8); s.beam(-0.8,0); s.screen(2.8,r.panels[0],'SPR 反射率屏'); return '屏面显示 p 偏振共振反射率。'
def shg_phase_match(s,v,r): return _scene(s,v,r,'crystal','非线性晶体')

SCENES={k:globals()[k] for k in ('beer_lambert','drude_metal','rabi_saturation','mie_scattering','blackbody_planck','photoelectric','spr_kretschmann','shg_phase_match')}
