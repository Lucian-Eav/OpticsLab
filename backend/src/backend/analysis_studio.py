"""Stateless optical analysis. Wavelengths at the API boundary are in nm."""
import math
from math import pi, sqrt

import numpy as np
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix='/api/analysis')


def require(condition, message):
    if not condition:
        raise HTTPException(400, message)


def numeric(v):
    return type(v) in (float, int) and -math.inf < v < math.inf and abs(v) <= np.finfo(float).max.item()


def number(data, key, default=None, *, positive=False):
    v = data.get(key, default) if isinstance(data, dict) else None
    require(numeric(v) and (not positive or v > 0), f'Invalid {key}')
    return float(v)


def points(data, minimum):
    require(isinstance(data, dict), 'Expected curve')
    x, y = data.get('x'), data.get('y')
    require(isinstance(x, list) and isinstance(y, list) and len(x) == len(y)
            and len(x) >= minimum and (minimum != 5 or len(x) <= 20000)
            and all(map(numeric, x)) and all(map(numeric, y)), 'Invalid x/y samples')
    return np.asarray(x, float), np.asarray(y, float)


def width(x, y):
    peak = np.argmax(y)
    level = (y.min()+y.max())/2
    left = np.flatnonzero(y[:peak] <= level)
    right = np.flatnonzero(y[peak+1:] <= level)
    if not left.size or not right.size or not np.ptp(y):
        return None
    def cross(i, j):
        return x[i]+(level-y[i])*(x[j]-x[i])/(y[j]-y[i])
    i, j = left[-1], peak+1+right[0]
    return cross(j, j-1)-cross(i, i+1)


def voigt(x, A, x0, sigma, gamma, y0):
    from scipy.special import voigt_profile
    return A*voigt_profile(x-x0, sigma, gamma)/voigt_profile(0, sigma, gamma)+y0


MODELS = {
    'linear': ('a b', 'ax+b', lambda x,a,b: a*x+b),
    'gaussian': ('A x0 sigma y0', 'A exp(−(x−x₀)²/(2σ²))+y₀',
                 lambda x,a,u,s,b: a*np.exp(-.5*((x-u)/s)**2)+b),
    'lorentzian': ('A x0 gamma y0', 'Aγ²/((x−x₀)²+γ²)+y₀',
                   lambda x,a,u,g,b: a/(1+((x-u)/g)**2)+b),
    'voigt': ('A x0 sigma gamma y0', 'A V(x−x₀;σ,γ)/V(0;σ,γ)+y₀', voigt),
    'exp_decay': ('A tau y0', 'A exp(−(x−xmin)/τ)+y₀',
                  lambda x,a,t,b: a*np.exp(-(x-x.min())/t)+b),
    'sine': ('A P phi y0', 'A sin(2πx/P+φ)+y₀', lambda x,a,p,f,b: a*np.sin(2*pi*x/p+f)+b),
}
LABELS = dict(a='斜率 a', b='截距 b', A='振幅 A', x0='中心 x₀', y0='基线 y₀',
              sigma='标准差 σ', gamma='半宽 γ', tau='寿命 τ', P='周期 P', phi='相位 φ')
GF = 2*sqrt(2*math.log(2))


def guess(model, x, y):
    order = np.argsort(x)
    x, y = x[order], y[order]
    span = np.ptp(x)
    require(span > 0, 'Need distinct x values')
    if model == 'linear':
        return np.polyfit(x,y,1)
    if model == 'exp_decay':
        return [y[0]-y[-1], span/4, y[-1]]
    if model == 'sine':
        grid = np.linspace(x[0], x[-1], len(x))
        signal = np.interp(grid,x,y)
        size = 8*len(x)
        spectrum = np.abs(np.fft.rfft(signal-signal.mean(), size))
        period = size*(grid[1]-grid[0])/(1+np.argmax(spectrum[1:]))
        angle = 2*pi*x/period
        a,b,base = np.linalg.lstsq(np.column_stack((np.sin(angle),np.cos(angle),np.ones_like(x))),y,rcond=None)[0]
        return [math.hypot(a,b), period, math.atan2(b,a), base]
    k = max(1,len(x)//20)
    base = np.median(np.r_[y[:k],y[-k:]])
    i = np.argmax(abs(y-base))
    amp = y[i]-base
    weights = np.maximum((y-base)*np.sign(amp),0)
    sigma = sqrt(np.average((x-x[i])**2, weights=weights)) if weights.sum() else 0
    fwhm = width(x, weights) or span/4
    if model == 'voigt':
        s = max(fwhm/3.6, 2e-6)
        return [amp,x[i],s,s,base]
    return [amp,x[i],(sigma or fwhm/GF) if model == 'gaussian' else fwhm/2,base]


def derived(model, p):
    if model == 'linear':
        return [('斜率 a',p[0]),('截距 b',p[1])]
    if model == 'gaussian':
        return [('半高宽 FWHM',GF*p[2]),('1/e² 半宽',2*p[2]),('峰值位置 x₀',p[1])]
    if model == 'lorentzian':
        return [('半高宽 FWHM',2*p[2])] + ([('品质估算 Q',abs(p[1])/(2*p[2]))] if p[1] else [])
    if model == 'voigt':
        g,l = GF*p[2],2*p[3]
        return [('高斯半高宽',g),('洛伦兹半高宽',l),
                ('Voigt 总半高宽 (Olivero-Longbothum)',.5346*l+sqrt(.2166*l*l+g*g))]
    if model == 'exp_decay':
        return [('衰减寿命 τ',p[1]),('半衰期 τ ln 2',p[1]*math.log(2)),('衰减率 1/τ',1/p[1])]
    rows = [('条纹周期 P',p[1]),('空间/时间频率 1/P',1/p[1])]
    if abs(p[3]) > 1e-9:
        rows.append(('条纹可见度 V',p[0]/abs(p[3])))
    return rows


@router.post('/fit')
def fit(body: dict):
    from scipy.optimize import curve_fit
    model = body.get('model')
    require(isinstance(model,str) and model in MODELS, 'Unknown model')
    x,y = points(body,5)
    names, formula, func = MODELS[model]
    keys = names.split()
    floor = np.nextafter(1e-6, math.inf) if model == 'voigt' else 0
    lower = [floor if k in ('sigma','gamma','tau','P') else -math.inf for k in keys]
    try:
        p,cov = curve_fit(func,x,y,p0=guess(model,x,y),bounds=(lower,np.inf),
                          method='trf',x_scale='jac',max_nfev=2000)
    except (RuntimeError,ValueError,ArithmeticError,np.linalg.LinAlgError) as exc:
        raise HTTPException(400,'Fit failed') from exc
    if model == 'sine':
        p[2] = (p[2]+(pi if p[0]<0 else 0)+pi)%(2*pi)-pi
        p[0] = abs(p[0])
    errors = np.sqrt(np.maximum(0,np.diag(cov)))
    params = [dict(key=k,label=LABELS[k],value=v,stderr=s if np.isfinite(s) else None,
                   unit='rad' if k=='phi' else '') for k,v,s in zip(keys,p,errors)]
    pred = func(x,*p)
    res = y-pred
    ss, total = np.sum(res**2),np.sum((y-y.mean())**2)
    require(np.isfinite(ss) and np.isfinite(total),'Fit outside numeric range')
    return dict(model=model,formula=formula,params=params,x=x.tolist(),y_fit=pred.tolist(),
                residuals=res.tolist(),rmse=sqrt(ss/len(y)),r2=1-ss/total if total else float(ss==0),
                derived=[[k,format(v,'.10g')] for k,v in derived(model,p)])


@router.post('/compare')
def compare(body: dict):
    curves = body.get('curves')
    require(isinstance(curves,list) and 2 <= len(curves) <= 4,'Expected 2–4 curves')
    metrics, samples = [], []
    for row in curves:
        x,y = points(row,2)
        require(all(isinstance(row.get(k),str) for k in ('id','label')), 'Invalid id or label')
        order = np.argsort(x)
        x,y = x[order],y[order]
        samples.append((x,y))
        weights = np.maximum(y,0)
        metrics.append(dict(id=row['id'],label=row['label'],x_peak=x[np.argmax(y)],y_max=y.max(),
                            y_min=y.min(),fwhm=width(x,y),area=float(np.trapezoid(y,x)),
                            centroid=np.average(x,weights=weights) if weights.sum() else None))
    a,b = metrics[:2]
    lo = max(x[0] for x,y in samples[:2])
    hi = min(x[-1] for x,y in samples[:2])
    pair = dict(label_a=a['label'],label_b=b['label'],has_overlap=bool(lo<hi),
                x_common=[],y_a=[],y_b=[],diff=[],rms_diff=None,max_abs_diff=None,correlation=None,
                peak_shift=b['x_peak']-a['x_peak'],peak_ratio=b['y_max']/a['y_max'] if a['y_max'] else None)
    if lo < hi:
        grid = np.linspace(lo,hi,400)
        u,v = (np.interp(grid,x,y) for x,y in samples[:2])
        diff = u-v
        pair.update(x_common=grid.tolist(),y_a=u.tolist(),y_b=v.tolist(),diff=diff.tolist(),
                    rms_diff=sqrt(np.mean(diff**2)),max_abs_diff=abs(diff).max(),
                    correlation=np.corrcoef(u,v)[0,1] if np.ptp(u) and np.ptp(v) else None)
    return dict(metrics=metrics,pair=pair)


# name, category, API range (nm), Sellmeier B and C (µm²). Schott N-series.
MATERIALS = {
    'nbk7': ('N-BK7 冕牌玻璃','玻璃',(300,2500),(1.03961212,.231792344,1.01046945),(.00600069867,.0200179144,103.560653)),
    'nsf11': ('N-SF11 重火石玻璃','玻璃',(380,2500),(1.73759695,.313747346,1.89878101),(.013188707,.0623068142,155.23629)),
    'nf2': ('N-F2 火石玻璃','玻璃',(360,2500),(1.39757037,.159201403,1.2686543),(.00995906143,.0546931752,119.248346)),
    'nlak9': ('N-LAK9 镧冕玻璃','玻璃',(360,2500),(1.46231905,.344399589,1.15508372),(.00724270156,.0243353131,85.4686868)),
    # Malitson (silica, fluorite), Malitson & Dodge (sapphire).
    'fused_silica': ('熔融石英 SiO₂','玻璃',(210,3700),(.6961663,.4079426,.8974794),(.0684043**2,.1162414**2,9.896161**2)),
    'caf2': ('氟化钙 CaF₂','晶体',(200,8000),(.5675888,.4710914,3.8484723),(.050263605**2,.1003909**2,34.649040**2)),
    'sapphire': ('蓝宝石 Al₂O₃ (o光)','晶体',(250,4000),(1.4313493,.65054713,5.3414021),(.0726631**2,.1193242**2,18.028251**2)),
    # Ghosh (1999), constant written as a zero-pole term; measured to 2172 nm.
    'calcite_o': ('冰洲石 CaCO₃ (o光)','晶体',(250,2200),(.73358749,.96464345,1.82831454),(0,.0194325203,120)),
    'calcite_e': ('冰洲石 CaCO₃ (e光)','晶体',(250,2200),(.35859695,.82427830,.14429128),(0,.0106689543,120)),
    # Daimon & Masumura (2007), retain all four published terms; extrapolated above 1129 nm.
    'water': ('纯水 H₂O (20°C)','液体',(300,1400),(.5684027565,.1726177391,.02086189578,.1130748688),
              (.005101829712,.01821153936,.02620722293,10.69792721)),
    # Tatian fit to Salzberg & Villa, extrapolated below 1357 nm.
    'silicon': ('单晶硅 Si (红外)','半导体',(1200,5000),(10.6684293,.0030434748,1.54133408),(.301516485**2,1.13475115**2,1104**2)),
    'gold': ('金属金 Au (Drude-Lorentz)','金属',(450,2500),(),()),
}


def dielectric(key, nm):
    from scipy.constants import c
    w = np.asarray(nm)/1000
    s, first, second = 1,0,0
    for b,k in zip(*MATERIALS[key][3:]):
        d = w*w-k
        s = s+b*w*w/d
        first = first-2*w*b*k/d**2
        second = second+2*b*k*(3*w*w+k)/d**3
    n = np.sqrt(s)
    dn = first/(2*n)
    d2n = (second/2-dn**2)/n
    # λ³ n'' contributes 1e-6 in SI; s²/m -> fs²/mm contributes 1e27.
    return dict(n=n,ng=n-w*dn,gvd_fs2_mm=w**3*d2n*1e21/(2*pi*c*c))


def gold(nm):
    from scipy.constants import c, h, e
    # Rakić et al., Appl. Opt. 37 (1998), Lorentz-Drude energies in eV.
    energy = h*c*1e9/(e*nm)
    wp = 9.03
    eps = 1-.760*wp**2/(energy*(energy+.053j))
    for f,g,w in [(.024,.241,.415),(.010,.345,.830),(.071,.870,2.969),
                  (.601,2.494,4.304),(4.384,2.214,13.32)]:
        eps = eps+f*wp**2/(w*w-energy**2-1j*g*energy)
    index = np.sqrt(eps)
    return dict(n=index.real,kappa=index.imag,reflectance=abs((index-1)/(index+1))**2,
                skin_depth_nm=nm/(2*pi*index.imag))


def metadata(key):
    name,category,limits,_,_ = MATERIALS[key]
    vd = None
    if key != 'gold' and limits[0] <= 486 and limits[1] >= 657:
        nf,nd,nc = dielectric(key,[486.1327,587.5618,656.2725])['n']
        vd = (nd-1)/(nf-nc)
    return dict(key=key,name=name,category=category,range_nm=limits,is_metal=key=='gold',vd=vd)


@router.get('/materials')
def materials():
    return [metadata(k) for k in MATERIALS]


@router.post('/materials/eval')
def evaluate(body: dict):
    keys = body.get('keys')
    require(isinstance(keys,list) and 1 <= len(keys) <= 5 and
            all(isinstance(k,str) and k in MATERIALS for k in keys),'Invalid materials')
    lo,hi,probe = (number(body,k,positive=True) for k in ('w_min_nm','w_max_nm','probe_nm'))
    require(lo<hi,'Invalid wavelength range')
    grid = np.linspace(lo,hi,240)
    rows = []
    for key in keys:
        row = metadata(key)
        low,high = row['range_nm']
        valid = (grid>=low)&(grid<=high)
        evaluate_at = gold if key=='gold' else lambda w: dielectric(key,w)
        for field,values in evaluate_at(grid[valid]).items():
            series = np.full(grid.size,None,dtype=object)
            series[valid] = values
            row[field] = series.tolist()
        row['probe'] = None
        if low <= probe <= high:
            data = evaluate_at(probe)
            n = data['n']
            if key!='gold':
                data.update(brewster_deg=math.degrees(math.atan(n)),vd=row['vd'],
                            critical_deg=math.degrees(math.asin(1/n)) if n>1 else None)
            row['probe'] = data
        rows.append(row)
    result = dict(wavelength_nm=grid.tolist(),probe_nm=probe,materials=rows)
    visible = [r for r in rows if r['vd'] is not None]
    if len(visible)==2 and visible[0]['vd']!=visible[1]['vd']:
        a,b = [r['vd'] for r in visible]
        f1,f2 = 100*(a-b)/a,100*(b-a)/b
        power = 0
        for row,f in zip(visible,(f1,f2)):
            nf,nd = dielectric(row['key'],[486.1327,587.5618])['n']
            power += (nf-1)/(nd-1)/f
        result['doublet_pair'] = dict(f_ref_mm=100.,f1_mm=f1,f2_mm=f2,secondary_spectrum_mm=1/power-100)
    return result


@router.post('/photonics')
def photonics(body: dict):
    from scipy.constants import c, h, e, epsilon_0
    mode,kind = body.get('mode'),body.get('input_kind')
    if mode=='gaussian_link':
        lam = number(body,'wavelength_nm',positive=True)*1e-6
        w = number(body,'waist_mm',positive=True)
        power = number(body,'power_mw',positive=True)
        m2 = number(body,'m2',1)
        na = number(body,'na',.25,positive=True)
        require(m2>=1 and na<=1,'Invalid M² or NA')
        intensity = 2*power*1e-3/(pi*w*w)
        return dict(rayleigh_mm=pi*w*w/(m2*lam),divergence_mrad=1e3*m2*lam/(pi*w),
                    peak_irradiance_w_cm2=intensity*100,peak_field_v_m=sqrt(2e6*intensity/(c*epsilon_0)),
                    airy_diameter_um=1220*lam/na,f_number_paraxial=.5/na,f_number_exact=.5*sqrt(1-na*na)/na)
    v = number(body,'value',positive=mode=='spectral')
    if mode=='spectral':
        shape = body.get('pulse_shape','gaussian')
        require(shape in ('gaussian','sech2'),'Invalid pulse shape')
        frequencies = dict(wavelength_nm=c*1e9/v,frequency_thz=v*1e12,wavenumber_cm1=c*100*v,energy_ev=v*e/h)
        require(isinstance(kind,str) and kind in frequencies,'Invalid spectral unit')
        freq = frequencies[kind]
        lam = c/freq
        bw = c*number(body,'bandwidth_nm',1,positive=True)*1e-9/lam**2
        return dict(wavelength_nm=lam*1e9,frequency_thz=freq*1e-12,wavenumber_cm1=.01/lam,
                    energy_ev=h*freq/e,angular_freq_rad_ps=2*pi*freq*1e-12,bandwidth_ghz=bw*1e-9,
                    pulse_fwhm_fs=(.4413 if shape=='gaussian' else .3148)*1e15/bw,coherence_length_um=c*1e6/bw)
    require(mode=='attenuation','Invalid mode')
    if kind in ('power_dbm','power_mw'):
        require(-3200<v<3080 if kind=='power_dbm' else v>0,'Invalid power')
        power = 10**(v/10) if kind=='power_dbm' else v
        return dict(power_mw=power,power_dbm=10*math.log10(power))
    require(kind in ('transmittance_pct','loss_db','od'),'Invalid attenuation unit')
    if kind=='transmittance_pct':
        require(v/100>0,'Invalid transmittance')
        od = -math.log10(v/100)
    else:
        od = v/10 if kind=='loss_db' else v
    require(-306<od<320,'Attenuation outside numeric range')
    t = 10**-od
    return dict(transmittance_pct=t*100,od=od,loss_db=10*od,amplitude_ratio=sqrt(t))


def element(row, n):
    require(isinstance(row,dict),'Invalid element')
    kind = row.get('kind')
    d,b,k,ratio = 0,0,0,1
    if kind in ('space','dielectric_slab'):
        d = number(row,'d_mm')
        require(d>=0,'Negative distance')
        b = d if kind=='space' else d/number(row,'n',positive=True)
    elif kind in ('thin_lens','curved_mirror'):
        f = number(row,'f_mm' if kind=='thin_lens' else 'R_mm')
        require(f!=0,'Zero focal length or radius')
        k = (-1 if kind=='thin_lens' else -2)/f
    elif kind in ('flat_interface','curved_interface'):
        n1 = number(row,'n1',positive=True)
        n = number(row,'n2',positive=True)
        ratio = n1/n
        if kind=='curved_interface':
            radius = number(row,'R_mm')
            require(radius!=0,'Zero radius')
            k = (ratio-1)/radius
    else:
        raise HTTPException(400,'Unknown element')
    return np.array([[1.,b],[k,ratio]]),d,n


@router.post('/abcd-cascade')
def cascade(body: dict):
    elements = body.get('elements')
    require(isinstance(elements,list) and 1<=len(elements)<=40,'Expected 1–40 elements')
    n = number(body,'n_in',1,positive=True)
    ray,beam = body.get('ray',{}),body.get('gaussian',{})
    y,theta = number(ray,'y0_mm',5),number(ray,'theta0_mrad',0)*.001
    lam = number(beam,'wavelength_nm',532,positive=True)*1e-6
    w = number(beam,'w0_mm',.5,positive=True)
    q = complex(number(beam,'z0_mm',0),pi*n*w*w/lam)
    total = np.eye(2)
    steps = []
    z = 0
    for index,row in enumerate(elements,1):
        matrix,d,n = element(row,n)
        z += d
        total = matrix@total
        y,theta = matrix@[y,theta]
        a,b,k,l = matrix.ravel()
        q = (a*q+b)/(k*q+l)
        inv = 1/q
        require(inv.imag<0 and np.isfinite(total).all(),'Invalid propagation')
        steps.append(dict(index=index,label=row.get('label',row['kind']),z_mm=z,y_mm=y,
                          theta_mrad=theta*1000,w_mm=sqrt(-lam/(pi*n*inv.imag)),
                          R_mm=1/inv.real if abs(inv.real)>1e-15 else None,matrix=total.tolist()))
    A,B,C,D = total.ravel()
    half = (A+D)/2
    def distance(v):
        return v/C if abs(C)>1e-12 else None
    return dict(matrix=total.tolist(),det=A*D-B*C,efl_mm=distance(-1),bfl_mm=distance(-A),
                ffl_mm=distance(D),h1_mm=distance(D-1),h2_mm=distance(1-A),half_trace=half,
                stable=bool(abs(half)<=1),steps=steps)
