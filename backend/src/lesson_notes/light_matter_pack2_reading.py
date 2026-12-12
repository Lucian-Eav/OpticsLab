"""Lessons, intuition hints, presets and coverage for Pack-2A."""
_K=('beer_lambert','drude_metal','rabi_saturation','mie_scattering','blackbody_planck','photoelectric','spr_kretschmann','shg_phase_match')
_FORMULAS={'beer_lambert':r'A(λ)=ε_A(λ)c_1l+ε_B(λ)c_2l', 'drude_metal':r'ε(ω)=1−ω_p²/[ω(ω+iγ)]', 'rabi_saturation':r'ρ_{ee}^{ss}=(s/2)/(1+s+4Δ²)', 'mie_scattering':r'Q_{sca}=2x^{-2}Σ_n(2n+1)(|a_n|²+|b_n|²)', 'blackbody_planck':r'B_\lambda=\frac{2hc^2}{\lambda^5[\exp(hc/(\lambda kT))-1]}', 'photoelectric':r'eV_s=hc/λ−W_0', 'spr_kretschmann':r'R_p=|r_p|²', 'shg_phase_match':r'I_{2ω}∝I_ω²L²sinc²(ΔkL/2)'}
LESSONS={k:(f'{k} 的实验引导', '改变旋钮并观察守恒量、谱线和空间分布之间的因果关系。', ((_FORMULAS[k], '单位和边界条件决定模型适用范围。'),), '读数应与单位、边界条件和适用范围一起解释。') for k in _K}
_knobs={
'beer_lambert':('c1','c2','path','w','stray'),'drude_metal':('metal','wp','gamma','energy'),'rabi_saturation':('rabi','detune','time','view'),'mie_scattering':('radius','w','n_rel','pol'),'blackbody_planck':('T','w_probe','compare'),'photoelectric':('cathode','w','intensity','voltage'),'spr_kretschmann':('angle','thickness','n_sample','w'),'shg_phase_match':('dk','L','pump','qpm','period')}
HINTS={(e,k):f'改变{k}会直接改变相应物理量，因此请同时观察曲线峰谷和读数单位。' for e,ks in _knobs.items() for k in ks}
PRESETS={
 'beer_lambert':(('清洁样品',{'stray':0}),('高浓度偏差',{'c1':4.2,'c2':3.8,'stray':5})),
 'drude_metal':(('银的可见光',{'metal':0,'energy':2.5}),('越过等离子体边界',{'metal':3,'wp':9,'energy':11})),
 'rabi_saturation':(('共振拉比',{'detune':0}),('大失谐',{'detune':4,'rabi':3})),
 'mie_scattering':(('瑞利小球',{'radius':.02}),('前向米氏瓣',{'radius':.8})),
 'blackbody_planck':(('太阳近似',{'T':5778}),('红热低温',{'T':2200})),
 'photoelectric':(('铯阴极',{'cathode':0,'w':365}),('锌截止',{'cathode':3,'w':260})),
 'spr_kretschmann':(('水样折射率',{'n_sample':1.333}),('高折射率样品',{'n_sample':1.40})),
 'shg_phase_match':(('严格相位匹配',{'dk':0}),('失配条纹',{'dk':1.2})),
}
SCAN_KEYS={'beer_lambert':'w','drude_metal':'energy','rabi_saturation':'time','mie_scattering':'radius','blackbody_planck':'T','photoelectric':'voltage','spr_kretschmann':'angle','shg_phase_match':'dk'}
COVERAGE={k:('使用专用实验',None,'使用 Pack-2A 专用解析或数值物理模型计算完整读数。') for k in _K}
