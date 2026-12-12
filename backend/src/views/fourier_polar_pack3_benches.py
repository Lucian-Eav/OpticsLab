"""Schematic optical benches for Pack-3A."""
def _scene(s,v,result,title):
    s.part('laser',-3.0,'相干光源'); s.beam(-3.0,-1.7); s.part('lens',-1.7,'傅里叶透镜'); s.part('sample',-.5,title); s.beam(-1.7,1.4); s.part('filter',.2,'频域滤波器'); s.beam(.2,2.2); s.screen(2.3,result.panels[0],'相机'); return '相机显示专用模型的二维结果。'
def fourier_props(s,v,result): return _scene(s,v,result,'物体平面')
def speckle_polygon(s,v,result): return _scene(s,v,result,'孔径/散射面')
def zernike_psf(s,v,result): return _scene(s,v,result,'泽尼克瞳面')
def phase_contrast(s,v,result): return _scene(s,v,result,'相衬样品')
def gs_cgh(s,v,result): return _scene(s,v,result,'SLM 全息片')
def optical_correlator(s,v,result): return _scene(s,v,result,'匹配滤波器')
def poincare_mueller(s,v,result):
    s.part('source', -2.5, '偏振光源')
    s.part('waveplate', -.8, '穆勒元件')
    s.beam(-2.5, 1.3)
    power = dict(result.trace.curves)['S0'][-1]
    s.detector(1.8, float(min(1, max(0, power))), 'Stokes 探测器')
    s.screen(2.5, result.panels[0], '邦加球投影')
    return '探测器记录出射 Stokes 向量。'
SCENES={k:fn for k,fn in locals().items() if k in ('fourier_props','speckle_polygon','zernike_psf','phase_contrast','gs_cgh','optical_correlator','poincare_mueller')}
