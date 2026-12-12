"""Pack-3A Fourier optics and polarization models (no GUI dependencies)."""
import numpy as np
from scipy.fft import fft2, ifft2, fftshift, ifftshift, fftfreq
from scipy.ndimage import map_coordinates
from ..model import Experiment, Knob, Result, Trace, Panel, choice, panel

N=160
def _grid(n=N):
    q=np.linspace(-1,1,n,endpoint=False); return np.meshgrid(q,q)
def _p(a,name,pal="intensity"):
    a=np.asarray(a); return Panel(a,name,(-1,1),(-1,1),"归一化坐标","归一化坐标",pal,equal=True)
def _trace(x, curves, title="扫描"):
    return Trace(np.asarray(x),curves,title,"参数","归一化响应")
def _exp(key,name,chapter,knobs,solve,desc="真实二维傅里叶光学模型"):
    return Experiment(key,name,chapter,desc,"观察参数对光场的影响","基于标量衍射与傅里叶变换","标量、相干、理想元件",tuple(knobs),solve)

def _fourier(v):
    x=(np.arange(N)-N//2)*.05  # mm; all supported shifts are whole pixels
    f=fftshift(fftfreq(N,.05)); X,Y=np.meshgrid(x,x)
    th=np.deg2rad(v['rot']); a=v['scale']; c,s=np.cos(th),np.sin(th)
    u=(c*X+s*Y)/a; w=(-s*X+c*Y)/a
    gaussian=np.exp(-.5*((u/.42)**2+(w/.23)**2))
    shape=int(v['shape'])
    obj=((abs(u)<=.8)&(abs(w)<=.4), np.maximum(0,1-abs(u)/1.3)*np.maximum(0,1-abs(w)/.7),
         gaussian, gaussian*(1+np.cos(2*np.pi*2.5*u))/2)[shape]
    # Fourier interpolation also supports fractional-pixel programmatic shifts.
    G=fftshift(fft2(ifftshift(obj)))*np.exp(-2j*np.pi*f*v['shift'])
    moved=fftshift(ifft2(ifftshift(G))); mag=abs(G); power=mag**2
    ratio=(abs(moved)**2).sum()/(power.sum()/N**2)
    # Interpolated half-power widths avoid the divergent RMS bandwidth of a hard slit.
    def width(axis,line):
        center=line.argmax(); half=line[center]/2
        def crossing(side):
            idx=np.flatnonzero(side<half)[0]; return idx-1+(side[idx-1]-half)/(side[idx-1]-side[idx])
        return (crossing(line[center:])+crossing(line[center::-1]))*(axis[1]-axis[0])
    product=width(x,obj[N//2].astype(float)**2)*width(f,power[N//2])
    fx,fy=np.meshgrid(f,f); moment=lambda a: np.sum(power*a)
    angle=.5*np.rad2deg(np.arctan2(2*moment(fx*fy),moment(fx**2-fy**2)))
    readings=[('水平截线半高宽积',f'{product:.4f}'),('频谱主轴倾角',f'{angle:.2f}°'),
              ('平移相位斜率',f'{-2*np.pi*v["shift"]:.4f} rad·mm'),('Parseval 能量比',f'{ratio:.4f}')]
    mag/=mag.max(); image=abs(moved)
    return Result([panel(image/image.max(),'物体透过率',x,x),panel(np.log1p(80*mag)/np.log(81),'对数幅度谱',f,f,'mm⁻¹','mm⁻¹')],
                  Trace(f,[('归一化幅度',mag[N//2]),('相位 / rad',np.angle(G[N//2]))],'水平频谱','空间频率 / mm⁻¹','幅度 / 相位'),readings)

def _speckle(v):
    X,Y=_grid(); X*=2.5; Y*=2.5; mode=int(v['mode']); r=v['ap']; n=int(v['sides']); f=fftshift(fftfreq(N,5/N)); x=X[0]
    if mode==0:
        sector=(np.arctan2(Y,X)+np.pi/n)%(2*np.pi/n)-np.pi/n
        ap=np.hypot(X,Y)*np.cos(sector)<=r*np.cos(np.pi/n)
        I=abs(fftshift(fft2(ifftshift(ap))))**2
        angles=np.arange(360); t=np.deg2rad(angles); radius=np.linspace(12,65,96)[:,None]
        samples=map_coordinates(I,[80+radius*np.sin(t),80+radius*np.cos(t)],order=1)
        profile=(samples*radius**2).mean(axis=0)
        trace=Trace(angles,[('方位强度',profile/profile.max())],'远场环带','方位角 / °','相对强度')
        obj=panel(ap.astype(float),'多边形孔径',x,x)
        vals=[('衍射星芒数',str(n if n%2==0 else 2*n)),('采样孔径面积',f'{ap.sum()*(5/N)**2:.4f} mm²')]
    else:
        rng=np.random.default_rng(int(v['seed'])); ap=np.hypot(X,Y)<=r
        phi=rng.uniform(-np.pi*v['rough'],np.pi*v['rough'],X.shape)
        field=ap*np.exp(1j*phi); I=abs(fftshift(fft2(ifftshift(field))))**2
        h,edges=np.histogram(I/I.mean(),bins=np.linspace(0,8,65)); centers=(edges[1:]+edges[:-1])/2
        trace=Trace(centers,[('实测密度',h/(I.size*np.diff(edges))),('负指数分布',np.exp(-centers))],'散斑强度统计','I / 平均强度','概率密度')
        obj=panel(np.angle(field)*ap,'孔内相位',x,x,palette='phase')
        vals=[('散斑对比度 C',f'{I.std()/I.mean():.4f}'),('散斑尺寸（首零估计）',f'{.61/r:.3f} mm⁻¹')]
    vals.extend([('峰值/均值比',f'{I.max()/I.mean():.2f}'),('相位半展宽',f'{v["rough"] if mode else 0:.2f}π')])
    return Result([panel(np.log1p(1000*I/I.max())/np.log(1001),'对数远场强度',f,f,'mm⁻¹','mm⁻¹'),obj],trace,vals)

def _zernike(v):
    X,Y=_grid(); rho=2*np.hypot(X,Y); t=np.arctan2(Y,X); inside=rho<=1
    modes=(np.sqrt(3)*(2*rho**2-1),np.sqrt(6)*rho**2*np.cos(2*t),np.sqrt(8)*(3*rho**3-2*rho)*np.cos(t),np.sqrt(5)*(6*rho**4-6*rho**2+1),np.sqrt(8)*rho**3*np.cos(3*t))
    coeff=[v[k] for k in ('defocus','astig','coma','spher','trefoil')]; rms=np.linalg.norm(coeff)
    W=sum(c*z for c,z in zip(coeff,modes))*inside
    ps=abs(fftshift(fft2(inside*np.exp(2j*np.pi*W))))**2
    S=ps.max()/float(inside.sum())**2; ps/=ps.max()
    mtf=abs(fftshift(fft2(ps))); mtf/=mtf.max()
    f=X[0]; u=abs(f); ideal=2/np.pi*(np.arccos(u)-u*np.sqrt(1-u*u))
    vals=[("波前 RMS",f"{rms:.4f} λ"),("波前 PV",f"{W.max()-W.min():.4f} λ"),("斯特列尔比 Strehl",f"{S:.3f}"),("马雷夏尔近似",f"{np.exp(-(2*np.pi*rms)**2):.3f}"),("衍射极限判定","是" if S>=.8 else "否")]
    return Result([_p(ps,'PSF'),_p(W,'波前 / λ','signed')],Trace(f,[('水平MTF',mtf[N//2]),('垂直MTF',mtf[:,N//2]),('理想MTF',ideal)],'调制传递函数','频率 / 截止频率','调制度'),vals)

def _phase(v):
    X,Y=_grid(); target=np.exp(-((X/.45)**2+(Y/.6)**2))*(np.hypot(X,Y)>.18)
    phi=v['phi_obj']*target/target.max(); F=fftshift(fft2(np.exp(1j*phi)))
    m=int(v['method']); transmission=(1,1j*v['att'],-1j*v['att'],0)[m]
    F[np.hypot(X,Y)*N/2<=v['spot_r']]*=transmission
    im=abs(ifft2(ifftshift(F)))**2; contrast=np.ptp(im)/(im.max()+im.min())
    vals=[('成像模式',('明场','正相衬','负相衬','暗场')[m]),('Michelson 对比度',f'{contrast:.5f}'),('样品最大相位',f'{phi.max():.3f} rad'),('零级振幅透射率',f'{abs(transmission):.3f}'),('相对明场增益','未定义（理想明场对比度为零）')]
    return Result([_p(im/im.max(),'显微像（峰值归一）'),_p(phi/phi.max(),'相位 / 最大相位')],Trace(X[0],[('中心行强度',im[N//2])],'中心行剖面','归一化位置','I / 入射强度'),vals)

def _target(kind,n=128):
    X,Y=np.indices((n,n)); k=int(kind); a=np.zeros((n,n),np.float32)
    if k==0: a[35:95,35:44]=1; a[86:95,35:75]=1; a[61:70,35:70]=1
    elif k==1:
        radius=np.hypot(X-64,Y-64); a[(abs(radius-30)<3)|(abs(radius-16)<2)]=1
    elif k==2: a[(abs(X-64)<5)&(abs(Y-35)<5)]=1; a[(abs(X-64)<5)&(abs(Y-93)<5)]=1; a[(abs(X-35)<5)&(abs(Y-64)<5)]=1; a[(abs(X-93)<5)&(abs(Y-64)<5)]=1
    else: a[(abs(X-64)<4)|(abs(Y-64)<4)]=1
    return a
def _gs(v):
    n=128; tar=ifftshift(_target(v['target'],n)); mask=tar>0; rng=np.random.default_rng(int(v['seed']))
    field=np.exp(1j*rng.uniform(-np.pi,np.pi,(n,n)).astype(np.float32)); F=fft2(field)
    it=int(v['iters']); levels=(0,16,4,2)[int(v['levels'])]; history=[]
    # Only nonzero target pixels need a phase in the backward projection.
    work=np.zeros_like(F); norm=n*n*np.sqrt(mask.sum())
    for _ in range(it):
        selected=F[mask]; work[mask]=selected/np.maximum(abs(selected),1e-20)
        u=ifft2(work)
        if levels:
            step=2*np.pi/levels; field=np.exp(1j*(step*np.rint(np.angle(u)/step)))
        else:
            field=np.divide(u,abs(u),out=np.ones_like(u),where=abs(u)>0)
        F=fft2(field); history.append(abs(F[mask]).sum()/norm)
    rec=abs(F)**2; efficiency=rec[mask].sum()/rec.sum(); ph=np.angle(field)
    vals=[('迭代次数',str(it)),('重建振幅相关系数',f'{history[-1]:.5f}'),('衍射效率',f'{100*efficiency:.2f}%'),('相对振幅 RMSE',f'{np.sqrt(max(0,2-2*history[-1])):.5f}'),('SLM 相位量化',f'{levels} 级' if levels else '连续相位')]
    return Result([_p(fftshift(rec)/rec.max(),'重建强度'),_p(ph.astype(float).clip(-np.pi,np.pi),'CGH 相位','phase')],Trace(np.arange(1,it+1),[('归一化振幅相关',np.array(history))],'交替投影收敛','迭代次数','相关系数'),vals)

def _corr(v):
    n = 128
    Y, X = np.indices((n, n))
    q = int(v['query'])
    def glyph(a,cx,cy):
        if a==0: return ((abs(X-cx)<4)&(abs(Y-cy)<25))|((abs(Y-cy+20)<4)&(abs(X-cx)<18))|((abs(Y-cy)<4)&(abs(X-cx)<18))|((abs(Y-cy-20)<4)&(abs(X-cx)<18))
        if a==1:return (abs(X-cx)<4)|(abs(Y-cy)<4)
        return (np.hypot(X-cx,Y-cy)<24)&(np.hypot(X-cx,Y-cy)>17)
    target_x = 38 + round(v['shift_x'] * 20)
    ref = glyph(q, 64, 64)
    scene = glyph(q, target_x, 64) | glyph((q+1)%3, 88, 35) | glyph((q+2)%3, 88, 92)
    scene = scene + v['noise'] * np.random.default_rng(4).normal(size=(n, n))
    H = np.conj(fft2(ref))
    if v['filter_type']:
        H /= abs(H) + 1e-8
    # Center zero lag at the reference position to report image coordinates.
    c = fftshift(abs(ifft2(fft2(scene) * H))**2)
    iy, ix = np.unravel_index(np.argmax(c), c.shape)
    psr = c.max() / (c.mean() + c.std() + 1e-12)
    vals = [('检出峰位', f'({ix},{iy})'), ('定位误差', f'{np.hypot(ix-target_x, iy-64):.1f} px'),
            ('峰旁瓣比 PSR', f'{psr:.2f}'), ('相关峰能量比 PCE', f'{c.max()/c.sum():.6f}'),
            ('滤波类型', ('CMF', 'POF')[int(v['filter_type'])])]
    return Result([_p(c/c.max(), '相关平面'), _p(scene, '输入场景')],
                  _trace(np.arange(n), [('峰行剖面', c[iy]/c.max())], '相关峰'), vals)

def _mueller(v):
    states=[(1,1,0,0),(1,0,1,0),(1,0,0,-1),(1,.5,.5,.5)]; S=np.array(states[int(v['in_state'])],float); S[1:]*=float(v['dop_in']); th=np.deg2rad(float(v['angle'])); p=np.deg2rad(float(v['param'])); e=int(v['elem']); c,s=np.cos(2*th),np.sin(2*th); M=np.eye(4)
    if e==0: R=np.array([[c*c,c*s,-s],[c*s,s*s,c], [s,-c,0]]); # replaced below
    if e==0:
        axis=np.array([c,s,0]); K=np.array([[0,-axis[2],axis[1]],[axis[2],0,-axis[0]],[-axis[1],axis[0],0]]); A=np.eye(3)*np.cos(p)+(1-np.cos(p))*np.outer(axis,axis)+np.sin(p)*K; M[1:,1:]=A
    elif e==1: M=np.array([[.5,.5*c,.5*s,0],[.5*c,.5*c*c,.5*c*s,0],[.5*s,.5*c*s,.5*s*s,0],[0,0,0,0]])
    elif e==2: a=2*th; M[1:,1:]=[[np.cos(a),-np.sin(a),0],[np.sin(a),np.cos(a),0],[0,0,1]]
    else: M[1:,1:]=np.eye(3)*(1-float(v['param'])/360)
    out=M@S; dop=np.linalg.norm(out[1:])/(out[0]+1e-15); t=np.linspace(0,1,80); arc=np.array([M*0 for M in t]); curves=[("s1",np.linspace(S[1],out[1],80)),("s2",np.linspace(S[2],out[2],80)),("s3",np.linspace(S[3],out[3],80)),("S0",np.linspace(S[0],out[0],80))]; vals=[("入射 Stokes",str(tuple(np.round(S,3)))),("出射 Stokes",str(tuple(np.round(out,3)))),("出射偏振度 DoP",f"{dop:.4f}"),("功率透过率",f"{out[0]/S[0]:.4f}"),("方位角 ψ",f"{np.rad2deg(.5*np.arctan2(out[2],out[1])):.2f}°")]; img=np.zeros((128,128,3)); img[...,0]=(out[1]+1)/2; img[...,1]=(out[2]+1)/2; img[...,2]=(out[3]+1)/2; return Result([Panel(img,"邦加球投影",(-1,1),(-1,1),"s1","s2","rgb")],_trace(t,curves,"邦加球轨迹"),vals)

EXPERIMENTS=(_exp("fourier_props","二维傅里叶变换性质实验室","傅里叶光学 · 空间频谱与衍射",[choice("shape","物体",("矩形孔","双矩形卷积","高斯光斑","斜条纹光栅"),0),Knob("scale","尺寸缩放","",.4,2.2,.1,1),Knob("rot","旋转","°",-90,90,1,20),Knob("shift","平移","mm",-1.5,1.5,.1,0)],_fourier),_exp("speckle_polygon","多边形衍射与激光散斑统计","傅里叶光学 · 空间频谱与衍射",[choice("mode","模式",("正多边形孔径衍射","粗糙表面激光散斑")),Knob("sides","边数","",3,8,1,6),Knob("ap","孔径半径","mm",.3,1.8,.1,.9),Knob("rough","粗糙度","π",0,2,.1,1.5),Knob("seed","种子","",1,8,1,1)],_speckle),_exp("zernike_psf","泽尼克像差多项式与 PSF","傅里叶光学 · 相干成像与传递函数",[Knob(k,k,"λ",-1.5,1.5,.1,d) for k,d in (("defocus",0),("astig",.4),("coma",.3),("spher",0),("trefoil",0))],_zernike),_exp("phase_contrast","泽尼克相衬显微术","傅里叶光学 · 计算全息与相衬",[choice("method","方法",("明场显微 (无相板)","正相衬 (+π/2 相移)","负相衬 (−π/2 相移)","暗场显微 (挡零级)")),Knob("phi_obj","相位延迟","rad",.05,1.2,.05,.35),Knob("att","零级衰减","",.1,1,.05,.4),Knob("spot_r","斑半径","像素",1,8,1,3)],_phase),_exp("gs_cgh","GS 迭代相位恢复与计算全息","傅里叶光学 · 计算全息与相衬",[choice("target","目标",("字母 F","同心双环","四点阵","十字准星")),Knob("iters","迭代","次",1,30,1,15),choice("levels","量化",("连续相位","16 级","4 级","2 级二值")),Knob("seed","种子","",1,5,1,1)],_gs),_exp("optical_correlator","光学相关器与匹配滤波","傅里叶光学 · 计算全息与相衬",[choice("query","查询",("匹配字母 F","匹配十字 +","匹配圆环 O")),choice("filter_type","滤波",("经典匹配滤波 (CMF)","纯相位匹配滤波 (POF)")),Knob("noise","噪声","",0,.6,.05,.1),Knob("shift_x","横向偏移","mm",-1.2,1.2,.1,0)],_corr),_exp("poincare_mueller","邦加球与穆勒矩阵变换","偏振光学 · 偏振态与表征",[choice("in_state","入射态",("水平线偏 H","45° 线偏 D","右旋圆偏 R","部分偏振光")),choice("elem","元件",("波片延迟器","线偏振片","光学旋光器","各向同性退偏器")),Knob("angle","方位角","°",-90,90,1,22.5),Knob("param","参数","°",0,360,1,90),Knob("dop_in","入射偏振度","",.2,1,.05,1)],_mueller))
