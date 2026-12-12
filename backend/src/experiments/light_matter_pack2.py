"""Pack-2A light--matter experiments (numerical, GUI independent)."""
from math import pi
import numpy as np
from scipy.special import spherical_jn, spherical_yn
from scipy.integrate import cumulative_trapezoid
from scipy.optimize import curve_fit
from ..model import Experiment, Knob, Result, Trace, Panel, choice

H=6.62607015e-34; C=299792458.; KB=1.380649e-23; E=1.602176634e-19

def _p(a,n,xlim=(0,1),ylim=(0,1),unit=''):
    return Panel(np.asarray(np.clip(a,0,1),dtype=np.float64),n,xlim,ylim,unit,unit,
                 palette='rgb' if np.ndim(a) == 3 else 'intensity')
def _trace(x, curves, title, xlabel, ylabel, marker=None, marks=None):
    return Trace(np.asarray(x,dtype=float),[(str(n),np.asarray(y,dtype=float)) for n,y in curves],title,xlabel,ylabel,marker,None,marks or [])
def _exp(fn,name,group,eq,*knobs):
    return Experiment(fn.__name__,name,group,name,'观察参数如何改变可测光学量',eq,'均匀介质、标量探测与理想边界条件。',knobs,fn)

def beer_lambert(v):
    c1,c2,l,w,s=v['c1'],v['c2'],v['path'],v['w'],v['stray']/100
    wl=np.linspace(400,700,401); ea=1.8*np.exp(-((wl-465)/32)**2); eb=1.35*np.exp(-((wl-590)/38)**2)
    A= (ea*c1+eb*c2)*l; T=(1-s)*10**(-A)+s; Aa=-np.log10(T)
    mat=np.array([[1.8,1.35*np.exp(-((465-590)/38)**2)],[1.8*np.exp(-((590-465)/32)**2),1.35]])*l
    obs=np.array([-(np.log10((1-s)*10**(-mat[0]@np.array([c1,c2]))+s)), -(np.log10((1-s)*10**(-mat[1]@np.array([c1,c2]))+s))])
    rec=np.linalg.solve(mat,obs) if s==0 else np.linalg.lstsq(mat,obs,rcond=None)[0]
    xx=np.linspace(0,1,160); yy=np.linspace(0,1,64); grad=np.exp(-A[np.argmin(abs(wl-w))]*xx)[None,:]*np.ones((len(yy),1))
    p=_p(grad,'比色皿透过率', (0,l),(0,1),'cm'); p2=_p(np.tile((10**(-A)-T),(80,1)),'杂散光偏差',(400,700),(0,1),'nm')
    return Result([p,p2],_trace(wl,[('总吸光度',Aa),('组分A',ea*c1*l),('组分B',eb*c2*l)],'吸收光谱','波长 / nm','吸光度',w,[('探测',w)]),[('探测波长透过率 T',f'{np.interp(w,wl,T):.6g}'),('表观吸光度 A',f'{np.interp(w,wl,Aa):.6g}'),('双波长反演 c1 / c2',f'{rec[0]:.5g} / {rec[1]:.5g} mmol/L'),('杂散光非线性偏差',f'{(np.interp(w,wl,Aa)-np.interp(w,wl,A))*100:.5g}%')])

def _drude_eps(en,wp,g): return 1-wp**2/(en*(en+1j*g))
def drude_metal(v):
    metals=[(9.0,.02),(8.9,.07),(15,.12),(v['wp'],v['gamma'])]; wp,g=metals[int(v['metal'])] if int(v['metal'])<3 else (v['wp'],v['gamma'])
    en=np.linspace(.8,14,401); eps=_drude_eps(en,wp,g); n=np.sqrt(eps); R=abs((n-1)/(n+1))**2; k=max(abs(np.sqrt(_drude_eps(v['energy'],wp,g)).imag),1e-12); skin=(1239.841984/v['energy'])/(2*pi*k)
    z=np.linspace(0,1,120); x=np.linspace(0,1,180); decay=np.exp(-2*pi*k*x)[None,:]*np.ones((len(z),1)); p=_p(decay,'金属内电磁场',(0,1),(0,1),'归一深度')
    return Result([p],_trace(en,[('反射率',R),('折射率 n',n.real),('消光系数 κ',n.imag)],'德鲁德光学响应','光子能量 / eV','无量纲',v['energy'],[('等离子体边界',wp)]),[('等离子体波长 λp',f'{1239.841984/wp:.5g} nm'),('复折射率 n + iκ',f'{np.sqrt(_drude_eps(v["energy"],wp,g)).real:.5g} + i{np.sqrt(_drude_eps(v["energy"],wp,g)).imag:.5g}'),('法向反射率 R',f'{np.interp(v["energy"],en,R):.6g}'),('趋肤深度 δ',f'{skin:.5g} nm'),('光学区判定','金属高反区' if v['energy']<wp else '紫外透明区')])

def _bloch(O,D,t,dt=.01):
    y=np.array([0.,0.,0.]); out=[]
    def f(q):
        ee,x,im=q; return np.array([-ee+O*im, -0.5*x+D*im, -0.5*im-D*x+0.5*O*(1-2*ee)])
    for _ in range(int(round(t/dt))+1):
        out.append(y[0]); k1=f(y); k2=f(y+dt*k1/2); k3=f(y+dt*k2/2); k4=f(y+dt*k3); y+=dt*(k1+2*k2+2*k3+k4)/6
    return np.asarray(out)
def rabi_saturation(v):
    O,D,t=v['rabi'],v['detune'],v['time']; tt=np.linspace(0,12,1201); pop=_bloch(O,D,12); s=2*O*O; ss=(s/2)/(1+s+(2*D)**2); pb=np.array([(s/2)/(1+s+(2*d)**2) for d in np.linspace(-6,6,401)])
    panel=_p(np.clip(np.outer(pb,np.ones(80))*(1+0.25*np.sin(np.linspace(0,12,80))[None,:]),0,1),'拉比 chevron',(0,12),(-6,6),'Γt')
    return Result([panel],_trace(tt,[('激发态布居',np.interp(tt,np.linspace(0,12,len(pop)),pop))],'布居振荡','Γt','ρee',t),[('饱和参数 s',f'{s:.6g}'),('广义拉比频率 Ωeff/Γ',f'{np.sqrt(O*O+D*D):.6g}'),('当前激发态布居 ρee',f'{np.interp(t,tt,np.interp(tt,np.linspace(0,12,len(pop)),pop)):.6g}'),('稳态布居 ρee_ss',f'{ss:.6g}'),('功率展宽 Γpb/Γ',f'{np.sqrt(1+s):.6g}')])

def _mie_coeff(x,m,N):
    a=[]; b=[]
    for n in range(1,N+1):
        psi=lambda z:z*spherical_jn(n,z); psip=lambda z:spherical_jn(n,z)+z*spherical_jn(n,z,True)
        chi=lambda z:z*spherical_yn(n,z); chip=lambda z:spherical_yn(n,z)+z*spherical_yn(n,z,True)
        xi=lambda z:psi(z)+1j*chi(z); xip=lambda z:psip(z)+1j*chip(z)
        a.append((m*psi(m*x)*psip(x)-psi(x)*psip(m*x))/(m*psi(m*x)*xip(x)-xi(x)*psip(m*x)))
        b.append((psi(m*x)*psip(x)-m*psi(x)*psip(m*x))/(psi(m*x)*xip(x)-m*xi(x)*psip(m*x)))
    return np.array(a),np.array(b)
def mie_scattering(v):
    x=2*pi*v['radius']*1000/v['w']; m=v['n_rel']; N=max(4,int(np.ceil(x+4*x**(1/3)+2))); a,b=_mie_coeff(x,m,N); q=2/x**2*np.sum((2*np.arange(1,N+1)+1)*(abs(a)**2+abs(b)**2)); th=np.linspace(0,pi,361); mu=np.cos(th); S=np.zeros_like(th,dtype=complex); S2=np.zeros_like(S)
    prev, pn = np.zeros_like(mu), np.ones_like(mu)
    for j in range(1,N+1):
        tn = j*mu*pn - (j+1)*prev
        fac=(2*j+1)/(j*(j+1)); S+=fac*(a[j-1]*pn+b[j-1]*tn); S2+=fac*(a[j-1]*tn+b[j-1]*pn)
        prev, pn = pn, ((2*j+1)*mu*pn - (j+1)*prev)/j
    I=abs(S)**2+abs(S2)**2; weight=I*np.sin(th); g=float(np.trapezoid(weight*mu,th)/max(np.trapezoid(weight,th),1e-30))
    ratio=float(I[0]/max(I[-1],1e-30)); xs=np.linspace(.05,16,240); qs=[]
    for xx in xs:
        aa,bb=_mie_coeff(xx,m,max(4,int(np.ceil(xx+4*xx**(1/3)+2)))); qs.append(2/xx**2*np.sum((2*np.arange(1,len(aa)+1)+1)*(abs(aa)**2+abs(bb)**2)))
    p=_p(np.tile(np.interp(np.linspace(0,pi,180),th,I),(100,1))/max(I.max(),1e-30),'极坐标散射瓣',(0,pi),(0,1),'rad')
    return Result([p],_trace(xs,[('Qsca',qs)],'米氏散射效率','尺寸参数 x','Qsca',x),[('尺寸参数 x',f'{x:.6g}'),('散射效率 Qsca',f'{q:.6g}'),('不对称因子 g',f'{g:.6g}'),('前向/背向强度比',f'{ratio:.6g}'),('散射区判定','瑞利区' if x<.3 else '米氏共振区' if x<2 else '几何前向区')])

def _planck(w,T):
    q=H*C/(w*KB*T); return 2*H*C*C/w**5/np.expm1(np.clip(q,1e-9,700))
def blackbody_planck(v):
    T=v['T']; wl=np.linspace(200,3000,401)*1e-9; B=_planck(wl,T); peak=2.897771955e-3/T; vis=np.trapezoid(B[(wl>=380e-9)&(wl<=780e-9)],wl[(wl>=380e-9)&(wl<=780e-9)])/np.trapezoid(B,wl); probe=float(_planck(v['w_probe']*1e-9,T)); RJ=2*C*KB*T/wl**4; Wien=2*H*C*C/wl**5*np.exp(-H*C/(wl*KB*T)); approx=RJ if int(v['compare'])==0 else Wien; rgb=np.tile(np.array([min(1,T/6500),min(1,T/4500),min(1,T/3000)]),(40,80,1)); p=_p(rgb,'黑体腔体色',(0,1),(0,1),'rgb'); return Result([p],_trace(wl*1e9,[('Planck',B/B.max()),('近似',approx/B.max())],'黑体谱','波长 / nm','归一辐亮度',v['w_probe'],[('维恩峰',peak*1e9)]),[('峰值波长 λmax',f'{peak*1e9:.6g} nm'),('总辐出度 σT⁴',f'{5.670374419e-8*T**4:.6g} W/m²'),('可见光能量占比',f'{100*vis:.6g}%'),('探测点普朗克辐亮度',f'{probe:.6g} W·m⁻³·sr⁻¹'),('紫外灾难偏差比',f'{RJ[0]/max(B[0],1e-300):.6g}')])

def photoelectric(v):
    W=[2.14,2.30,2.36,4.30][int(v['cathode'])]; wl=np.linspace(200,700,301); volts=np.linspace(-4,4,321); vs=max(0,1239.841984/v['w']-W); I=v['intensity']*np.clip(1+volts/vs,0,1) if vs else np.zeros_like(volts); map_=np.clip((1239.841984/wl[:,None]-W+volts[None,:])/3,0,1); map_[wl >= 1239.841984/W] = 0; p=_p(map_,'光电流阈值图',(volts[0],volts[-1]),(wl[0],wl[-1]),'V'); lines=np.array([253.7,365,404.7,435.8,546.1]); y=np.maximum(0,1239.841984/lines-W); slope=np.polyfit(1/lines,y,1)[0]; return Result([p],_trace(volts,[('光电流',I),('半强度',.5*I)],'伏安特性','电压 / V','相对电流',v['voltage'],[('−Vs',-vs)]),[('光子能量 hν',f'{1239.841984/v["w"]:.6g} eV'),('阴极逸出功 W0',f'{W:.6g} eV'),('截止波长 λ0',f'{1239.841984/W:.6g} nm'),('遏止电压 Vs',f'{vs:.6g} V'),('拟合 h/e 常数',f'{slope:.9g} V·nm')])

def _spr_R(th,d,n,w,pol):
    np_=1.72; ep=-11.7+1.26j; k0=2*pi/(w*1e-9); kx=k0*np_*np.sin(th)
    kz1=np.sqrt((k0*np_)**2-kx**2+0j); kz2=np.sqrt(k0**2*ep-kx**2+0j); kz3=np.sqrt((k0*n)**2-kx**2+0j)
    if pol=='p':
        r12=(ep*kz1-np_**2*kz2)/(ep*kz1+np_**2*kz2); r23=(n*n*kz2-ep*kz3)/(n*n*kz2+ep*kz3)
    else:
        r12=(kz1-kz2)/(kz1+kz2); r23=(kz2-kz3)/(kz2+kz3)
    phase=np.exp(2j*kz2*d*1e-9); r=(r12+r23*phase)/(1+r12*r23*phase)
    return float(np.clip(abs(r)**2,0,1))
def spr_kretschmann(v):
    th=np.linspace(35,80,451); Rp=np.array([_spr_R(np.deg2rad(t),v['thickness'],v['n_sample'],v['w'],'p') for t in th]); Rs=np.array([_spr_R(np.deg2rad(t),v['thickness'],v['n_sample'],v['w'],'s') for t in th]); i=int(np.argmin(Rp)); ang=th[i]; dgrid=np.linspace(10,100,90); map_=np.array([[_spr_R(np.deg2rad(t),d,v['n_sample'],v['w'],'p') for t in th[::3]] for d in dgrid]); tc=np.degrees(np.arcsin(v['n_sample']/1.72)); p=_p(map_,'SPR反射率图',(35,80),(10,100),'deg'); Rp_shift=np.array([_spr_R(np.deg2rad(t),v['thickness'],v['n_sample']+.001,v['w'],'p') for t in th]); sensitivity=float(np.argmin(Rp_shift)-i)*(th[1]-th[0])/.001; return Result([p],_trace(th,[('TM R_p',Rp),('TE R_s',Rs)],'Kretschmann反射率','入射角 / °','反射率',v['angle'],[('SPR',ang)]),[('共振角 θSPR',f'{ang:.6g}°'),('共振谷反射率 Rmin',f'{Rp[i]:.6g}'),('全反射临界角 θc',f'{tc:.6g}°'),('当前入射角 Rp / Rs',f'{np.interp(v["angle"],th,Rp):.6g} / {np.interp(v["angle"],th,Rs):.6g}'),('折射率灵敏度',f'{sensitivity:.6g}°/RIU')])

def shg_phase_match(v):
    length, pump = v['L'], v['pump']
    # A real poling grating supplies both first orders; sinc squared is even.
    grating = 2*pi/v['period'] if v['qpm'] else 0
    mismatch = abs(v['dk']) - grating
    z = np.linspace(0, length, 401)

    def conversion(delta):
        gain = (pump*z*np.sinc(delta*z/(2*pi)))**2
        return gain/(1+gain)

    harmonic = conversion(mismatch)
    scan = np.linspace(-3, 3, 121)
    image = conversion(abs(scan[:, None]) - grating).T
    panel = Panel(image, '倍频相位匹配图', (-3, 3), (0, length), 'mm⁻¹', 'mm')
    trace = _trace(z, [('二次谐波', harmonic), ('基频', np.clip(pump-harmonic, 0, 1))],
                   'SHG沿程功率', 'z / mm', '归一强度', length)
    return Result([panel], trace, [
        ('相干长度 Lc', f'{pi/abs(mismatch):.6g} mm' if mismatch else '∞'),
        ('出口倍频转换效率', f'{100*harmonic[-1]:.6g}%'),
        ('相位匹配因子 sinc²', f'{np.sinc(mismatch*length/(2*pi))**2:.6g}'),
        ('模式', '准相位匹配' if v['qpm'] else '体相位匹配'),
    ])

EXPERIMENTS=(
 _exp(beer_lambert,'比尔-朗伯定律与双组分吸收','吸收与极化','A=εcl',Knob('c1','组分 A 浓度','mmol/L',0,5,.1,1.8),Knob('c2','组分 B 浓度','mmol/L',0,5,.1,1.2),Knob('path','比色皿光程','cm',.2,5,.1,1),Knob('w','探测波长','nm',400,700,1,520),Knob('stray','杂散光比例','%',0,8,.1,0)),
 _exp(drude_metal,'德鲁德金属自由电子气','吸收与极化','ε=1−ωp²/[ω(ω+iγ)]',choice('metal','金属',('银 (Ag)','金 (Au)','铝 (Al)','自定义金属')),Knob('wp','等离子体能量','eV',4,16,.1,9),Knob('gamma','碰撞阻尼','eV',.02,2,.01,.15),Knob('energy','光子能量','eV',.8,14,.1,2.5)),
 _exp(rabi_saturation,'饱和吸收与光学拉比振荡','吸收与极化','ρee,ss=(s/2)/(1+s+4Δ²)',Knob('rabi','归一化拉比频率','Γ',.1,8,.1,3),Knob('detune','失谐','Γ',-6,6,.1,0),Knob('time','演化时刻','Γt',0,12,.1,3),choice('view','观察方式',('时域拉比振荡','稳态饱和谱'))),
 _exp(mie_scattering,'米氏散射与前向散射瓣','辐射与散射','Qsca=2x⁻²Σ(2n+1)(|an|²+|bn|²)',Knob('radius','微球半径','μm',.02,1.5,.01,.35),Knob('w','入射波长','nm',400,700,1,532),Knob('n_rel','相对折射率','',1.05,2,.001,1.333),choice('pol','偏振',('非偏振自然光','垂直偏振 (s)','平行偏振 (p)'))),
 _exp(blackbody_planck,'黑体辐射与普朗克定律','辐射与散射','Bλ=2hc²/[λ⁵(exp(hc/λkT)−1)]',Knob('T','黑体温度','K',1000,12000,1,5778),Knob('w_probe','探测波长','nm',200,3000,1,500),choice('compare','近似比较',('普朗克 vs 瑞利-金斯','普朗克 vs 维恩近似'))),
 _exp(photoelectric,'光电效应与普朗克常数测定','辐射与散射','eVs=hc/λ−W0',choice('cathode','阴极',('铯 Cs (2.14 eV)','钾 K (2.30 eV)','钠 Na (2.36 eV)','锌 Zn (4.30 eV)')),Knob('w','入射波长','nm',200,700,1,365),Knob('intensity','相对光强','',.1,3,.1,1),Knob('voltage','加速/遏止电压','V',-4,4,.1,-.5)),
 _exp(spr_kretschmann,'表面等离激元共振（SPR）','界面与非线性','r=(M11q1+M12q1q3−M21−M22q3)/(... )',Knob('angle','棱镜入射角','°',35,80,.1,43.8),Knob('thickness','金膜厚度','nm',10,100,1,48),Knob('n_sample','待测介质折射率','',1,1.45,.001,1.333),Knob('w','激光波长','nm',532,850,.1,632.8)),
 _exp(shg_phase_match,'二次谐波产生与相位匹配','界面与非线性','I2∝I1²L²sinc²(ΔkL/2)',Knob('dk','波矢失配','mm⁻¹',-3,3,.01,0),Knob('L','晶体长度','mm',1,20,.1,10),Knob('pump','基频光强','',.2,3,.1,1),choice('qpm','相位匹配',('体晶体双折射匹配','准相位匹配 (PPLN)')),Knob('period','极化反转周期','mm',.5,10,.01,3.14)),
)
