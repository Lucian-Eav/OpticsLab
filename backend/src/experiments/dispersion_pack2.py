"""Physics models for dispersion and spectroscopy teaching benches."""
import numpy as np
from scipy.fft import rfft, rfftfreq, next_fast_len
from scipy.special import voigt_profile
from scipy.signal import find_peaks

from ..model import Experiment, Knob, Result, Trace, choice, panel

GLASS = {
    "N-BK7 冕牌玻璃": ((1.03961212, .231792344, 1.01046945), (.00600069867, .0200179144, 103.560653)),
    "N-SF11 重火石": ((1.73759695, .313747346, 1.89878101), (.013188707, .0623068142, 155.23629)),
    "熔融石英 SiO₂": ((.6961663, .4079426, .8974794), (.00467914826, .0135120631, 97.9340025)),
    "N-F2 火石玻璃": ((1.39757037, .159201403, 1.2686543), (.00995906143, .0546931752, 119.248346)),
    "N-LAK9": ((1.46231905, .344399589, 1.15508372), (.00724270156, .0243353131, 85.4686868)),
}
F, D, C = 486.13, 587.56, 656.27


def sellmeier(glass, wavelength_nm):
    b, c = GLASS[glass]
    l2 = (np.asarray(wavelength_nm, dtype=float) / 1000.) ** 2
    return np.sqrt(1 + sum(bi * l2 / (l2 - ci) for bi, ci in zip(b, c)))


def abbe(glass):
    nd, nf, nc = (float(sellmeier(glass, x)) for x in (D, F, C))
    return nd, (nd - 1) / (nf - nc)


def _read(label, value, unit=""):
    return label, f"{value:.6g}{(' ' + unit) if unit else ''}"


def _prism(v):
    glass = tuple(GLASS)[int(v["glass"])]
    wl = np.linspace(400, 700, 601)
    angle = np.deg2rad(v["apex"])
    inc = np.deg2rad(v["inc"])
    n = sellmeier(glass, wl)
    r1 = np.arcsin(np.clip(np.sin(inc) / n, -1, 1))
    r2 = angle - r1
    out = n * np.sin(r2)
    valid = np.abs(out) <= 1
    dev = np.rad2deg(inc + np.arcsin(np.clip(out, -1, 1)) - angle)
    dev[~valid] = np.nan
    now = float(np.interp(v["w"], wl, np.nan_to_num(dev, nan=0.)))
    nd, vd = abbe(glass)
    nf, nc = float(sellmeier(glass, F)), float(sellmeier(glass, C))
    dmin = np.rad2deg(2*np.arcsin(np.clip(nd*np.sin(angle/2), -1, 1))-angle)
    # Cartesian panel with an actual triangular prism and RGB ray paths.
    image = np.zeros((181, 321, 3), dtype=np.float32)
    for row in range(181):
        x = np.arange(321)
        y = row
        tri = (x > 126) & (x < 190) & (y > 36) & (y < 145) & (y < 36 + (x-126)*1.72) & (y < 145-(x-126)*1.72)
        image[row, tri] = (.23, .48, .82)
    # Approximate separated outgoing directions; red is least deviated (top).
    for i, (idx, color) in enumerate(((0, (1., .12, .08)), (300, (.2, 1., .12)), (-1, (.25, .25, 1.)))):
        x0, y0 = 27, 113-i*8
        dev_i = float(dev[idx]) if np.isfinite(dev[idx]) else 40.
        slope = -np.tan(np.deg2rad(np.clip(dev_i, 0, 70)-25))
        for x in range(x0, 310):
            y = int(y0 + slope * max(0, x-190)) if x > 190 else y0
            if 0 <= y < 181:
                image[y, x] = color
    if valid.any():
        trace = Trace(wl[valid], [("折射率 n", n[valid]), ("偏向角 δ / °", dev[valid])], "玻璃色散与棱镜偏向", "波长 / nm", "n / °", v["w"], "w", [("F", F), ("d", D), ("C", C)])
    else:
        trace = Trace(wl, [("折射率 n", n)], "折射率色散（棱镜全反射）", "波长 / nm", "n", v["w"], "w", [("F", F), ("d", D), ("C", C)])
    panels = [panel(image, "白光经棱镜分色截面", [0, 321], [0, 181], "示意 x", "示意 y", "rgb")]
    span = float(np.ptp(dev[valid])) if valid.any() else 0.
    readings = [_read("阿贝数 Vd", vd), _read("nd 折射率", nd), _read("当前偏向角 δ", now, "°") if valid[np.argmin(abs(wl-v["w"]))] else ("当前偏向角 δ", "全反射"), _read("最小偏向角 δmin", dmin, "°") if nd*np.sin(angle/2)<=1 else ("最小偏向角 δmin", "无透射解"), _read("F–C 角色散张角 Δδ", span, "°")]
    return _result(panels, trace, readings)


def _powers(fd, mode):
    vd1, vd2 = abbe("N-BK7 冕牌玻璃")[1], abbe("N-SF11 重火石")[1]
    if mode == 0:
        p1 = (1/fd) * vd1/(vd1-vd2)
        p2 = -p1*vd2/vd1
        return ((p1, "N-BK7 冕牌玻璃"), (p2, "N-SF11 重火石"))
    glass = "N-BK7 冕牌玻璃" if mode == 1 else "N-SF11 重火石"
    return ((1/fd, glass),)


def _doublet(v):
    fd, mode = v["f_target"], int(v["mode"])
    wl = np.linspace(400, 700, 601)
    elements = _powers(fd, mode)
    phi = np.zeros_like(wl)
    for power, glass in elements:
        phi += power * (sellmeier(glass, wl)-1)/(sellmeier(glass, D)-1)
    focal = 1/phi
    shift = focal-fd
    colors = [("F", F), ("d", D), ("C", C)]
    fF, fc, fnow = (float(np.interp(x, wl, focal)) for x in (F, C, v["w"]))
    refshift = np.interp(wl, [400, 700], [0, 0])
    traces = [("色焦双胶合 Δf", shift)]
    if mode != 0:
        traces = [("单片透镜 Δf", shift)]
    else:
        singlet = 1/((sellmeier("N-BK7 冕牌玻璃", wl)-1)/(sellmeier("N-BK7 冕牌玻璃", D)-1)/fd)
        traces.append(("BK7 单片对照 Δf", singlet-fd))
    tr = Trace(wl, traces, "焦距随波长漂移", "波长 / nm", "Δf / mm", v["w"], "w", [(k,x) for k,x in colors])
    img = np.zeros((181, 321, 3), np.float32)
    img[82:99, 35:286] = (.65,.65,.68)
    img[65:115, 95:108] = (.28,.52,.8)
    focal_marks = [float(np.interp(x, wl, focal)) for x in (C,D,F)]
    if mode != 0:
        focal_marks = [float(np.interp(x, wl, focal)) for x in (C,D,F)]
    for y, xf, color in zip((75,90,105), focal_marks, ((1,.12,.08),(.2,1,.12),(.25,.35,1))):
        end = int(np.clip(120 + (xf-fd)*1.8, 140, 286))
        for x in range(109,end):
            yy = int(y+(x-109)*(90-y)/(end-109))
            img[yy,x] = color
    img[:, 286:291] = (.95,.86,.15)
    p = panel(img, "透镜色焦与像面色斑示意", [0,321], [0,181], "示意 x", "示意 y", "rgb")
    residual = float(np.interp(D,wl,focal)-np.interp(F,wl,focal)) if mode == 0 else float(np.interp(D,wl,focal)-np.interp(F,wl,focal))
    readings = [_read("目标焦距 fd",fd,"mm"), _read("F–C 纵向色差",abs(fF-fc),"mm"), _read("二级光谱残差 fd−fF",residual,"mm"), _read("当前波长离焦 Δf",fnow-fd,"mm"), _read("焦面色斑直径",abs(fF-fc)*v["ap"]/fd,"mm")]
    return _result([p],tr,readings)


def _source(kind, center):
    if kind == 0:
        return np.array([1.,.82]), np.array([589.0,589.6])
    if kind == 1:
        return np.array([.72,1.,.66]), np.array([546.1,577.0,579.1])
    return np.array([1.]), np.array([center])


def _fts(v):
    L, kind = v["opd_max"], int(v["source"])
    center = v["w_zoom"]
    amps, lines = _source(kind, center)
    # Sampling faster than the highest optical carrier avoids aliasing the
    # interferogram; a zero-padded FFT then interpolates its spectral peaks.
    half = int(np.ceil(L/.00012))
    opd = np.linspace(-L,L,2*half+1)
    line_nu = 1e6/lines  # cycles/mm
    interferogram = np.sum(amps[:,None]*np.cos(2*np.pi*line_nu[:,None]*opd),axis=0)
    if kind == 2:
        # Analytic cosine transform of a Gaussian in wavenumber, sigma=30/mm.
        interferogram *= np.exp(-2*(np.pi*30*opd)**2)
    dc = amps.sum()
    intensity = dc + interferogram
    window = (np.ones(opd.size), np.hanning(opd.size), np.blackman(opd.size))[int(v["apod"])]
    nfft = next_fast_len(max(16384, opd.size*8))
    centered = np.zeros(nfft)
    centered[:half+1] = ((intensity-dc)*window)[half:]
    centered[-half:] = ((intensity-dc)*window)[:half]
    recovered = rfft(centered).real
    freq = rfftfreq(nfft, d=opd[1]-opd[0])
    # Convert positive wavenumber bins to wavelength and keep a local spectral band.
    width = (3,40,30)[kind]
    valid = (freq > 1e6/(center+width)) & (freq < 1e6/(center-width))
    lam = 1e6/freq[valid]
    spec = recovered[valid]
    order = np.argsort(lam)
    lam, spec = lam[order], spec[order]
    wl = lam
    sp = spec
    sp /= max(sp.max(),1e-30)
    tr = Trace(wl,[("恢复光谱",sp)],"FTS FFT 光谱恢复","波长 / nm","归一化强度",center,"w_zoom",[(f"{x:g} nm",x) for x in lines])
    image = np.zeros((180,300,3),np.float32)
    for col, indices in enumerate(np.array_split(np.arange(opd.size),300)):
        samples = intensity[indices]/dc
        lo, hi = np.rint(85*np.array([samples.min(), samples.max()])).astype(int)
        image[lo:hi+1,col] = (.12,.60,.78)
        envelope = window[indices[len(indices)//2]]
        image[np.rint(85*(1+np.array([-envelope,envelope]))).astype(int),col] = (1,.75,.16)
    dnu_cm = 5/L
    resolution_nm = center**2/1e7*dnu_cm
    state = "不适用"
    side = ("矩形旁瓣约 -13 dB", "Hann 旁瓣约 -31 dB", "Blackman 旁瓣约 -58 dB")[int(v["apod"])]
    if kind == 0:
        peaks,_ = find_peaks(recovered,height=.25*recovered.max(),prominence=.04*recovered.max())
        peak_nm = 1e6/freq[peaks]
        state = "已分辨" if all(np.any(abs(peak_nm-w)<.29) for w in lines) else "未分辨"
    reads = [_read("最大光程差 Lmax",L,"mm"),_read("理论波数分辨率 Δν̃",dnu_cm,"cm⁻¹"),_read("对应波长分辨率 Δλ",resolution_nm,"nm"),("窗函数旁瓣抑制",side),("钠双线分辨状态",state)]
    return _result([panel(image,"干涉强度（蓝）与加窗范围（金）",[-L,L],[0,179/85],"光程差 / mm","I / 直流强度","rgb")],tr,reads)


def _voigt(v):
    temp, pressure, mass = v["temp"],v["pressure"],v["mass"]
    c=299792458.; k=1.380649e-23; mu=1.66053906660e-27; nu0=c/589e-9
    sigma=nu0/c*np.sqrt(k*temp/(mass*mu))/1e9
    gamma=.005+.015*pressure
    span = max(8, 40*max(sigma, gamma))
    x=np.linspace(-span, span, 4001)
    sig=sigma
    voigt=voigt_profile(x,sig,gamma)
    gauss=np.exp(-x*x/(2*sig*sig))/(sig*np.sqrt(2*np.pi))
    lorentz=gamma/(np.pi*(x*x+gamma*gamma))
    fG=2*np.sqrt(2*np.log(2))*sig
    fL=2*gamma
    fV=.5346*fL+np.sqrt(.2166*fL*fL+fG*fG)
    p_axis = np.linspace(.1,200,141)
    img = voigt_profile(x,sig,.005+.015*p_axis[:,None])
    tr=Trace(x,[("Voigt 精确线型",voigt),("纯高斯",gauss),("纯洛伦兹",lorentz)],"谱线轮廓","失谐 Δν / GHz","谱密度 / GHz⁻¹",v["detune"],"detune")
    dominant="碰撞展宽" if fL>fG else "多普勒展宽"
    reads=[_read("多普勒半高宽 ΔνD",fG,"GHz"),_read("碰撞洛伦兹半高宽 ΔνL",fL,"GHz"),_read("Voigt 总半高宽 ΔνV",fV,"GHz"),_read("Voigt 形状比 a",gamma/(np.sqrt(2)*sigma)),("主导展宽机理",dominant)]
    return _result([panel(img,"压力与频率上的 Voigt 谱线图",x,p_axis,"GHz","kPa","intensity")],tr,reads)


def _result(panels,tr,readings):
    return Result(panels,tr,readings)


EXPERIMENTS=(
 Experiment("prism_sellmeier","棱镜色散与光学玻璃阿贝数","材料色散与脉冲","Sellmeier 色散决定棱镜分光","比较不同玻璃的色散","n²=1+Σ Bk λ²/(λ²−Ck)","各向同性透明玻璃、几何光学棱镜",(choice("glass","玻璃材料",("N-BK7 冕牌玻璃","N-SF11 重火石","熔融石英 SiO₂","N-F2 火石玻璃")),Knob("apex","顶角","°",30,70,1,60),Knob("inc","入射角","°",20,75,1,49),Knob("w","读取波长","nm",400,700,1,587.6)),_prism),
 Experiment("achromatic_doublet","消色差双胶合透镜","材料色散与脉冲","两种玻璃的色散相消","检查残余二级光谱","φ1+φ2=1/f, φ1/V1+φ2/V2=0","薄透镜接触组合、旁轴近似",(choice("mode","透镜配置",("消色差双胶合 (BK7+SF11)","单冕牌透镜 (BK7)","单火石透镜 (SF11)")),Knob("f_target","目标焦距","mm",50,300,1,150),Knob("ap","半口径","mm",5,30,1,15),Knob("w","读取波长","nm",400,700,1,587.6)),_doublet),
 Experiment("fts_spectrometer","傅里叶变换光谱仪（FTS）","高分辨光谱仪","最大光程差决定傅里叶分辨率","观察双线何时可分辨","I(Δ)=∫S(ν̃)[1+cos(2πν̃Δ)]dν̃","Michelson 干涉、有限光程差",(choice("source","光源",("钠双线 (589.0/589.6 nm)","汞绿+黄三线","高斯宽带连续谱")),Knob("opd_max","最大光程差","mm",.1,2,.01,.8),choice("apod","窗函数",("矩形窗 (Boxcar)","汉宁窗 (Hann)","布莱克曼窗 (Blackman)")),Knob("w_zoom","谱心微调","nm",540,610,.1,589.3)),_fts),
 Experiment("voigt_broadening","原子谱线展宽与 Voigt 线型","高分辨光谱仪","热运动与碰撞共同改变谱线","区分高斯核心和洛伦兹翼","V(Δν)=Re[w(z)]/(σ√(2π))","钠原子共振线、热平衡气体",(Knob("temp","气体温度","K",50,3000,1,600),Knob("pressure","缓冲气压","kPa",.1,200,.1,25),Knob("mass","原子质量","u",1,200,1,23),Knob("detune","频率失谐","GHz",-8,8,.1,0)),_voigt),
)
