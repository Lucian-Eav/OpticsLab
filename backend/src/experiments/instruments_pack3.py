"""Dedicated numerical models for optical instruments (Pack 3B)."""
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.special import jn_zeros, jv, kv

from ..model import Experiment, Knob, choice, Panel, Trace, Result

_C = 299792458.0
_VC = 2.4048255577


def _panel(a, name, palette="intensity", xlim=(-1, 1), ylim=(-1, 1)):
    return Panel(np.asarray(a, dtype=float), name, xlim, ylim, "mm", "mm", palette)


def _psi(v):
    n = 128
    q = np.linspace(-1, 1, n)
    x, y = np.meshgrid(q, q)
    amp, lam = v['amp'], v['w']
    if int(v['surface']) == 0:
        h = np.sqrt(4-x*x-y*y)
    elif int(v['surface']) == 1:
        h = x*y
    else:
        h = sum(.5*(1-np.tanh((np.hypot(x-c, y)-.26)/.13)) for c in (-.45,.45))
    h = amp*(h-h.min())/np.ptp(h)
    phi = 4*np.pi*h/lam
    eps = v['step_err']/100
    frames = np.array([.5 + .45*np.cos(phi + k*np.pi/2*(1+eps)) for k in range(4)])
    wrapped = np.arctan2(frames[3]-frames[1], frames[0]-frames[2])
    # Unwrap the center column first, then propagate outward; unwrap each row from it.
    c = n//2
    spine = np.unwrap(wrapped[:, c])
    left = np.unwrap(wrapped[:, c::-1], axis=1)[:, ::-1]
    right = np.unwrap(wrapped[:, c:], axis=1)
    unwrapped = np.column_stack((left[:, :-1], right)) + (spine-wrapped[:, c])[:, None]
    rec = lam/(4*np.pi)*(unwrapped-unwrapped.mean())+h.mean()
    err = float(np.sqrt(np.mean((rec-h)**2)))
    center = n//2
    phase_count = int(np.count_nonzero(np.diff(wrapped[center]) > np.pi) + np.count_nonzero(np.diff(wrapped[center]) < -np.pi))
    if int(v['stage']) == 1:
        tiled = np.block([[frames[0], frames[1]], [frames[2], frames[3]]])
        p0 = _panel(tiled, '四步原始干涉帧 · 2×2', 'intensity')
    else:
        p0 = _panel(wrapped, '四步相移包裹相位', 'phase')
    trace = Trace(q, [('真实面形', h[center]), ('重建面形', rec[center]), ('包裹相位', wrapped[center])], '相移干涉面形重建', '归一化口径 x', 'nm / rad')
    reads = [('真实面形 PV', f'{np.ptp(h):.4g} nm'), ('重建面形 PV', f'{np.ptp(rec):.4g} nm'), ('重建 RMS 误差', f'{err:.4g} nm'), ('包裹跳变条纹数', str(phase_count)), ('相移步进误差', f'{v["step_err"]:.3g} %')]
    return Result([p0, _panel((rec-rec.min())/np.ptp(rec), '重建面形高度（归一化）')], trace, reads)


_POLES = tuple(float(jn_zeros(l, 1)[0]) for l in range(3))


def _lp_root(l, V):
    lo = 0. if l == 0 else _POLES[l-1]
    if V <= lo:
        return None
    # Multiply through by J_l: its first zero bounds the branch, not a root.
    def f(u):
        w = np.sqrt((V-u)*(V+u))
        tail = w*kv(abs(l-1), w)/kv(l, w) if w else 0.
        return u*jv(l-1, u) + tail*jv(l, u)
    return brentq(f, lo, min(V, _POLES[l]), xtol=1e-15)


@lru_cache(maxsize=1)
def _dispersion_curves():
    axis = np.linspace(.5, 10, 161)
    curves = []
    for l in range(3):
        roots = [_lp_root(l, z) for z in axis]
        curves.append((f'LP{l}1（截止段为零）', np.array([
            0. if u is None else 1-(u/z)**2 for z,u in zip(axis,roots)])))
    return axis, curves


def _fiber(v):
    n1, delta = v['n1'], v['delta']/100
    n2 = n1*(1-delta)
    na = np.sqrt(n1*n1-n2*n2)
    lam_um, a = v['w']/1000, v['radius']
    V = 2*np.pi*a/lam_um*na
    sel = int(v['mode_sel']); ls = (0, 1, 2); l = ls[sel]
    root = _lp_root(l, V)
    q = np.linspace(-2.5*a, 2.5*a, 151); x, y = np.meshgrid(q, q); r = np.hypot(x, y)/a; theta=np.arctan2(y,x)
    if root is not None:
        ww = np.sqrt(max(V*V-root*root, 1e-12))
        field=jv(l, root*r)
        outside = r>1
        field[outside]=jv(l,root)*kv(l,ww*r[outside])/kv(l,ww)
        image=(field*np.cos(l*theta))**2
        image /= image.max()
        neff=np.sqrt(n2*n2+(ww/V)**2*(n1*n1-n2*n2))
    else:
        image=np.zeros_like(r); neff=None
    vv, curves = _dispersion_curves()
    trace=Trace(vv,curves,'LP 模归一化传播常数','V','b',V,None,[('单模截止',_VC)])
    tau=n1*(n1-n2)/(_C*n2)*1e12 # ns/km
    theta=np.degrees(np.arcsin(min(na,1)))
    reads=[('数值孔径 NA / 接收半角',f'{na:.8f} / {theta:.5f}°'),('归一化频率 V',f'{V:.10f}'),('单模截止波长',f'{2*np.pi*a*na/_VC*1000:.5f} nm'),('模式有效折射率',f'{neff:.9f}' if neff else '该模式已截止'),('模间色散',f'{tau:.6g} ns/km')]
    reads.append(('导模数（含偏振）','单横模' if V<=_VC else f'多模；大 V 估计 {V**2/2:.2f}'))
    panel=_panel(image,'LP 模横截面强度'+('（已截止）' if root is None else ''),'intensity',(-2.5*a,2.5*a),(-2.5*a,2.5*a))
    angle = np.linspace(0, 2*np.pi, 201)
    panel.paths.append((a*np.cos(angle), a*np.sin(angle), 'line'))
    panel.xunit = panel.yunit = 'µm'
    return Result([panel],trace,reads)


def _telescope(v):
    inst=int(v['inst']); fo,fe,tube=v['fo'],v['fe'],v['tube']
    f1 = fo if inst<2 else max(4,min(40,fo/10))
    f2 = -fe if inst==1 else fe
    image_z = f1 + (tube if inst==2 else 0)
    length = image_z + f2
    M = -f1/f2 if inst<2 else -tube/f1*250/fe
    er = f2*length/image_z
    scan=np.linspace(10,60,100); mags=np.abs(fo/scan) if inst<2 else abs((-tube/max(4,min(40,fo/10)))*(250/scan))
    lens_trace=np.array([fo+z if inst==0 else fo-z if inst==1 else tube+max(4,min(40,fo/10))+z for z in scan])
    trace=Trace(scan,[('放大率绝对值',mags),('系统长度',lens_trace)],'系统放大率与长度','目镜焦距 / mm','倍率 / mm',fe,'fe')
    if length <= 0:
        return Result([_panel(np.zeros((150,260)), '无法构成正间距伽利略系统')], trace,
                      [('视觉/角放大率 M','不可实现'),('像正倒性质','无'),('所需镜筒长度',f'{length:g} mm'),('出瞳距','无'),('出瞳直径比','无')])
    # State (height, slope) at each lens: refraction changes slope; drift changes height.
    start = -f1*image_z/tube if inst==2 else -.2*length
    end = length + max(1.4*er,.18*length,2)
    xx = np.linspace(start,end,501)
    rays=[]
    for field in (0., v['field']):
        for height in (-.04*f1,0.,.04*f1):
            t0 = (height-field)/(-start) if inst==2 else np.tan(np.deg2rad(field))
            t1 = t0-height/f1
            h2 = height+length*t1
            t2 = t1-h2/f2
            ray=np.where(xx<0,height+t0*xx,np.where(xx<length,height+t1*xx,h2+t2*(xx-length)))
            rays.append(ray)
    ymax=max(np.max(np.abs(rays))*1.12,1.)
    img=np.zeros((201,len(xx),3))
    img[100,:,:]=.19
    for z, shade in ((0,(.45,.75,1)),(length,(.45,.75,1))):
        img[:,np.argmin(abs(xx-z)),:]=shade
    for i,ray in enumerate(rays):
        iy=np.rint(100+100*ray/ymax).astype(int)
        img[iy,np.arange(len(xx))]=(.95,.74,.24) if i<3 else (.22,.88,.64)
    p=_panel(img,'轴上与离轴光束 · 物镜和目镜','rgb',(start,end),(-ymax,ymax))
    if inst!=1:
        p.probes.append(('中间实像',image_z,0.))
    p.probes.append(('虚出瞳' if er<0 else '实出瞳',length+er,0.))
    reads=[('视觉/角放大率 M',f'{M:+.6g}'),('像正倒性质','倒像' if M<0 else '正像'),('系统总长',f'{length:.4g} mm'),('出瞳距 / Eye Relief',f'{er:.4g} mm'),('出瞳与物镜直径比',f'{abs(f2/image_z):.4g}')]
    return Result([p],trace,reads)


def _zern(x,y,v):
    r2=x*x+y*y
    return v['defocus']*(2*r2-1)+v['astig']*(x*x-y*y)+v['coma']*x*(3*r2-2)


def _shack(v):
    N=(7,9,11)[int(v['mla_n'])]; Rp=4.; pitch=2*Rp/N; xs=np.linspace(-Rp+pitch/2,Rp-pitch/2,N); xx,yy=np.meshgrid(xs,xs); mask=xx*xx+yy*yy<=Rp*Rp
    # Analytic slopes of the selected Zernike-like modal basis.
    X,Y=xx/Rp,yy/Rp; dWx=(v['defocus']*4*X+v['astig']*2*X+v['coma']*(9*X*X+3*Y*Y-2))/Rp
    dWy=(v['defocus']*4*Y-v['astig']*2*Y+v['coma']*6*X*Y)/Rp
    # Aberrations are in waves at 550 nm, while lens positions are in mm.
    scale = .00055*v['f_mla']
    cx, cy = xx+scale*dWx, yy+scale*dWy
    # Centroids of the ideal symmetric point-spread functions.
    A=[]; b=[]
    for x,y,ok,sx,sy in zip(X.ravel(),Y.ravel(),mask.ravel(),((cx-xx)/scale).ravel(),((cy-yy)/scale).ravel()):
        if ok:
            A.extend([[4*x/Rp,2*x/Rp,(9*x*x+3*y*y-2)/Rp],[4*y/Rp,-2*y/Rp,6*x*y/Rp]])
            b.extend([sx,sy])
    coeff=np.linalg.lstsq(np.asarray(A),np.asarray(b),rcond=None)[0]
    q=np.linspace(-1,1,128); gx,gy=np.meshgrid(q,q); pupil=gx*gx+gy*gy<=1
    def wave(x,y,c): return c[0]*(2*(x*x+y*y)-1)+c[1]*(x*x-y*y)+c[2]*x*(3*(x*x+y*y)-2)
    true=wave(gx,gy,[v['defocus'],v['astig'],v['coma']]); rec=wave(gx,gy,coeff); residual=float(np.sqrt(np.mean((true[pupil]-rec[pupil])**2)))
    pixels=np.linspace(-Rp,Rp,481); spots=np.zeros((481,481))
    # Pixel-integrated square-aperture diffraction spots on the focal plane.
    from scipy.special import sici
    width=scale/pitch
    def integrated_sinc(t):
        return sici(2*np.pi*t)[0]/np.pi - t*np.sinc(t)**2
    edges=np.r_[pixels-.5*(pixels[1]-pixels[0]),pixels[-1]+.5*(pixels[1]-pixels[0])]
    px=np.diff(integrated_sinc((edges[:,None]-cx[mask])/width),axis=0)
    py=np.diff(integrated_sinc((edges[:,None]-cy[mask])/width),axis=0)
    spots=py@px.T
    spots=np.clip(spots/spots.max(),0,1)
    row=64; trace=Trace(q,[('真实波前',true[row]),('重建波前',rec[row]),('局部斜率 dW/dx',np.gradient(true[row],q))],'哈特曼质心与波前重建','归一化瞳面 x','波前 / λ')
    reads=[('有效子孔径数',str(int(mask.sum()))),('最大光斑质心偏移',f'{1000*np.hypot(cx-xx,cy-yy)[mask].max():.4g} µm'),('真实波前 RMS',f'{np.sqrt(np.mean(true[pupil]**2)):.4g} λ'),('重建波前 RMS',f'{np.sqrt(np.mean(rec[pupil]**2)):.4g} λ'),('波前重建残差',f'{residual:.3g} λ')]
    p=_panel(spots,'夏克-哈特曼焦斑阵列','intensity',(-Rp,Rp),(-Rp,Rp))
    for edge in np.linspace(-Rp,Rp,N+1):
        p.paths.extend([([edge,edge],[-Rp,Rp],'line'),([-Rp,Rp],[edge,edge],'line')])
    return Result([p,_panel(np.where(pupil,rec,0),'最小二乘重建波前','signed',(-Rp,Rp),(-Rp,Rp))],trace,reads)


def _oct(v):
    lam,bw=v['w0'],v['bw']; n=v['n_tissue']; zair=2*np.log(2)/np.pi*(lam*1e-9)**2/(bw*1e-9)*1e6; ztis=zair/n
    x=np.linspace(-1,1,81); center=len(x)//2
    # Optical depth from the surface; a known reference delay separates conjugates.
    z0=np.zeros_like(x); z1=n*v['d1']*(1+.10*np.sin(np.pi*x)); z2=z1+n*v['d2']
    delay=90.; dk=.002; count=4096; nfft=8192
    k0=2*np.pi/(lam*.001); k=k0+(np.arange(count)-count//2)*dk
    width=2*np.pi*(bw*.001)/(lam*.001)**2
    source=np.exp(-4*np.log(2)*((k-k0)/width)**2)
    sample=sum(r*np.exp(2j*k[:,None]*(delay+z)) for r,z in zip((.16,.045,-.032),(z0,z1,z2)))
    # Balanced reference ports remove DC and sample autocorrelation before the FFT.
    signal=source[:,None]*(abs(1+sample)**2-abs(1-sample)**2)/4
    depth=np.arange(nfft//2+1)*np.pi/(dk*nfft)-delay
    keep=(depth>=-min(delay,2*zair+6)) & (depth<=z2.max()+2*zair+6)
    depth=depth[keep]; image=abs(np.fft.rfft(signal,n=nfft,axis=0)[keep]); image/=image.max()
    log=np.clip(1+20*np.log10(np.maximum(image,1e-12))/52,0,1)
    interfaces=[z[center] for z in (z0,z1,z2)]
    trace=Trace(depth,[('中心 A 扫包络',image[:,center])],'OCT 深度反射率','相对表面的光学深度 / µm','归一化包络',marks=list(zip(('组织表面','表皮底部','基底底部'),interfaces)))
    state='三界面轴向分离' if ztis < min(v['d1'],v['d2']) else '层间峰部分重叠'
    reads=[('空气轴向分辨率',f'{zair:.12f} µm'),('组织内轴向分辨率',f'{ztis:.12f} µm'),('表皮光学厚度',f'{n*v["d1"]:.3f} µm'),('第二界面光学深度',f'{interfaces[1]:.3f} µm'),('层间分辨状态',state)]
    p=_panel(log,'分层组织 OCT B 扫（52 dB）','intensity',(-1,1),(depth[0],depth[-1]))
    p.yunit='µm'
    return Result([p],trace,reads)


EXPERIMENTS=(
 Experiment('psi_unwrap','四步相移干涉术与相位解包裹','精密干涉计量','四帧相移恢复镜面高度','相位跳变如何恢复连续表面？','φw=atan2(I3−I1,I0−I2), h=λφ/4π','单色相干照明与理想成像', (choice('surface','测试面形',('球面微凸起','鞍形像散面','阶梯双峰面')),Knob('amp','面形峰谷高度','nm',150,1500,10,780),Knob('w','测试激光波长','nm',450,680,1,632.8),Knob('step_err','相移器步进误差','%',-15,15,.1,0),choice('stage','显示阶段',('包裹相位 vs 解包裹对比','四步原始干涉帧'))),_psi),
 Experiment('step_fiber','阶跃光纤：NA、V 数与模式色散','导波与集成光子','求解阶跃光纤 LP 模及色散','工作波长下所选模式是否受导？','uJ(l−1)(u)/Jl(u)=−wK(l−1)(w)/Kl(w)','弱导近似 LP 模分类与圆对称阶跃折射率', (Knob('n1','纤芯折射率','',1.45,1.52,.001,1.468),Knob('delta','相对折射率差','%',.1,2.5,.01,.35),Knob('radius','纤芯半径','µm',2,25,.1,4.5),Knob('w','工作波长','nm',633,1625,1,1550),choice('mode_sel','模式选择',('基模 LP₀₁','一阶模 LP₁₁','高阶模 LP₂₁'))),_fiber),
 Experiment('telescope_microscope','望远镜与复式显微镜光学系统','现代成像与传感','旁轴光线追迹与角放大率','焦距组合如何改变像向和眼距？','Mθ=−fo/fe; Mmic=−(L/fobj)(250/fe)','薄透镜 ABCD 与近轴有限光线追迹', (choice('inst','仪器类型',('开普勒望远镜 (倒像)','伽利略望远镜 (正像)','复式显微镜')),Knob('fo','物镜焦距','mm',8,300,1,160),Knob('fe','目镜焦距','mm',10,60,1,20),Knob('tube','镜筒间隔','mm',100,250,1,160),Knob('field','入射视场角/物高','',.5,6,.1,2.5)),_telescope),
 Experiment('shack_hartmann','夏克-哈特曼波前传感器','现代成像与传感','子孔径斜率反演 Zernike 波前','质心阵列能否恢复入射像差？','Δxij=fMLA ∂W/∂x','圆形瞳面与小斜率子孔径采样', (Knob('defocus','离焦','λ',-2,2,.01,.8),Knob('astig','像散','λ',-2,2,.01,-.5),Knob('coma','彗差','λ',-2,2,.01,.4),choice('mla_n','微透镜阵列规模',('7×7 阵列','9×9 阵列','11×11 阵列')),Knob('f_mla','微透镜焦距','mm',5,25,.1,12)),_shack),
 Experiment('oct_tomography','光学相干断层扫描（OCT）','现代成像与传感','低相干干涉生成分层组织断层图','带宽怎样控制轴向分辨率？','δz=(2ln2/π)λ₀²/Δλ','高斯光源谱与弱反射多界面样品', (Knob('w0','中心波长','nm',750,1350,1,840),Knob('bw','光谱带宽 FWHM','nm',15,150,1,60),Knob('d1','表皮层厚度','µm',20,160,1,75),Knob('d2','基底层厚度','µm',20,160,1,95),Knob('n_tissue','组织平均折射率','',1.3,1.5,.01,1.38)),_oct),
)
