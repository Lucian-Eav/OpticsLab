"""Phenomenon guides matching the assumptions and controls of each experiment.

Equations are MathText source without dollar delimiters. All surrounding text
is separate so Chinese prose and mathematical notation can use different fonts.
"""

from dataclasses import dataclass
from .lesson_notes.wave_matter_reading import OVERVIEWS as WAVE_MATTER
from .lesson_notes.wave_solver_reading import OVERVIEWS as WAVE_SOLVERS
from .lesson_notes.measure_reading import LESSONS as INTERFACE_MEASUREMENTS
from .lesson_notes.nearfield_reading import LESSONS as NEAR_FIELD
from .lesson_notes.film_reading import LESSONS as FILMS
from .lesson_notes.coherence_reading import LESSONS as COHERENCE
from .lesson_notes.surface_reading import LESSONS as SURFACE
from .lesson_notes.spectral_reading import LESSONS as SPECTRAL
from .lesson_notes.heterodyne_reading import LESSONS as HETERODYNE
from .lesson_notes.aperture_reading import LESSONS as APERTURE
from .lesson_notes.propagation_reading import LESSONS as PROPAGATION
from .lesson_notes.imaging_reading import LESSONS as DIFFRACTION_IMAGING
from .lesson_notes.holography_reading import LESSONS as HOLOGRAPHY
from .lesson_notes.vector_reading import LESSONS as VECTOR
from .lesson_notes.crystal_workshop_reading import LESSONS as CRYSTALS
from .lesson_notes.polar_measure_reading import LESSONS as POLAR_MEASURE
from .lesson_notes.active_polar_reading import LESSONS as ACTIVE_POLAR
from .lesson_notes.guide_reading import LESSONS as GUIDED_OPTICS
from .lesson_notes.geometric_reading import LESSONS as GEOMETRIC_LESSONS
from .lesson_notes.gaussian_laser_reading import LESSONS as GAUSSIAN_LASER_LESSONS
from .lesson_notes.light_matter_pack2_reading import LESSONS as LIGHT_MATTER_PACK2_LESSONS
from .lesson_notes.dispersion_pack2_reading import LESSONS as DISPERSION_PACK2_LESSONS
from .lesson_notes.fourier_polar_pack3_reading import LESSONS as FOURIER_POLAR_PACK3_LESSONS
from .lesson_notes.instruments_pack3_reading import LESSONS as INSTRUMENTS_PACK3_LESSONS


@dataclass(frozen=True)
class Lesson:
    lead: str
    mechanism: str
    formulas: tuple[tuple[str, str], ...]
    takeaway: str


LESSONS: dict[str, Lesson] = {
    **{key: Lesson(*parts) for key, parts in
       (WAVE_MATTER | WAVE_SOLVERS | INTERFACE_MEASUREMENTS | NEAR_FIELD | FILMS
        | COHERENCE | SURFACE | SPECTRAL | HETERODYNE | APERTURE | PROPAGATION
        | DIFFRACTION_IMAGING | HOLOGRAPHY | VECTOR | CRYSTALS | POLAR_MEASURE | ACTIVE_POLAR
        | GUIDED_OPTICS | GEOMETRIC_LESSONS | GAUSSIAN_LASER_LESSONS).items()},
    **{key: Lesson(*parts) for key, parts in (LIGHT_MATTER_PACK2_LESSONS | DISPERSION_PACK2_LESSONS).items()},
    **{key: Lesson(*parts) for key, parts in (INSTRUMENTS_PACK3_LESSONS | FOURIER_POLAR_PACK3_LESSONS).items()},
    "wave": Lesson(
        "平面波的波峰排成平行直线。点光源的球面波在经过光源的截面上呈同心圆。",
        "同时达到振动峰值的位置具有相同的相位。固定一个位置看，电场每经过一个周期便重复一次。"
        "沿传播方向看，相邻波峰相距一个波长。球面波视图保留相位，将几何扩散造成的振幅衰减除去。",
        (
            (r"\frac{E}{E_0}=\cos\!\left(\frac{2\pi s}{\lambda}-\omega t\right)",
             "λ 是波长。时间相位推进一周，沿传播方向追踪的同一波峰恰好前进一个波长。"),
            (r"s_{\rm plane}=x\cos\theta+y\sin\theta,\quad s_{\rm sphere}=\sqrt{x^2+y^2}",
             "平面波取沿传播方向的投影距离，θ 从 x 轴量起。球面波取到点源的距离。"),
            (r"\Delta x=\frac{\lambda}{|\cos\theta|}",
             "在同一时刻沿水平线取样，两相邻波峰间的距离是 Δx。传播角等于 90° 时，整条水平线上各点同相。"),
        ),
        "保持平面波方向不变，把时间相位从 0° 调到 180°。原来位于波峰的点会落在波谷。",
    ),
    "material": Lesson(
        "光穿过介质时，相邻波峰的距离会改变，振幅也可能沿深度逐渐减小。",
        "束缚电子在入射电场驱动下振动。接近共振频率时，电子与外场的相位关系迅速变化，"
        "同时阻尼使一部分光能转化为介质内的能量。折射率曲线和吸收曲线由同一振子响应给出。",
        (
            (r"n+i\kappa=\sqrt{1+\frac{f}{1-u^2-i\gamma u}}",
             "u 是驱动频率与共振频率之比，f 表示振子强度，γ 表示归一化阻尼。"),
            (r"\frac{I(z)}{I(0)}=\exp\!\left(-\frac{4\pi\kappa z}{\lambda_0}\right)",
             "κ 是消光系数，λ₀ 是真空波长。图中显示的电场振幅衰减后，其平方给出相对光强。"),
            (r"\frac{\ell_E}{\lambda_0}=\frac{1}{2\pi\kappa},\qquad"
             r"\frac{\ell_I}{\lambda_0}=\frac{1}{4\pi\kappa}",
             "在深度 ℓᴇ 处振幅降到初值的 1/e，在深度 ℓɪ 处光强降到初值的 1/e。可在以真空波长为单位的横轴上估计这两个距离。"),
        ),
        "保持默认阻尼和振子强度，把驱动频率比从 0.50 调到 1.00。共振附近的场在更浅的位置就已明显衰减。",
    ),
    "rayleigh": Lesson(
        "同一个小粒子在较短波长下散射更多的光。对非偏振照明，前向和后向散射同样强。",
        "当粒径远小于波长时，整个粒子近似一个受驱动的电偶极子。其振幅随粒子体积增大，"
        "散射截面随振幅的平方增大。方向图描绘各方向的相对亮度，截面曲线给出散射总量。",
        (
            (r"\frac{\sigma}{\sigma_{\rm ref}}=\left(\frac{r}{r_{\rm ref}}\right)^6"
             r"\left(\frac{\lambda_{\rm ref}}{\lambda}\right)^4",
             "r 是球半径。参考值对应半径 12 nm、波长 532 nm，粒子折射率保持不变。"),
            (r"\frac{I(\theta)}{I(0)}=\frac{1+\cos^2\theta}{2}",
             "θ 是散射方向与入射方向的夹角。侧向 90° 的亮度是前向的一半。"),
            (r"x=\frac{2\pi r}{\lambda}\ll 1",
             "尺寸参数 x 衡量入射波在粒子尺度上的相位变化。x 很小时，可把整个小球近似为一个振荡偶极子。"),
        ),
        "固定波长，把粒子半径从 8 nm 改为 16 nm。相对散射截面变为 64 倍，归一化方向图的形状保持不变。",
    ),
    "interface": Lesson(
        "光从较高折射率的介质射向较低折射率的介质时，入射角超过临界角，反射率达到 1。",
        "界面两侧的相位必须沿界面连续。越过临界角后，第二介质内的场沿界面传播，"
        "沿法线方向指数衰减，形成倏逝场。在此无损模型中，穿过界面的平均法向功率为零。",
        (
            (r"n_1\sin\theta_1=n_2\sin\theta_2,\qquad \sin\theta_{\rm c}=\frac{n_2}{n_1}",
             "角度从界面法线量起。临界角只在入射折射率 n₁ 大于透射折射率 n₂ 时存在。"),
            (r"\tan\theta_{\rm B}=\frac{n_2}{n_1},\qquad R_{\rm p}(\theta_{\rm B})=0",
             "布儒斯特角处 p 偏振的反射消失。切换 s 和 p 时，场图分别显示电场和磁场。"),
            (r"\frac{\ell_E}{\lambda_0}=\frac{1}{2\pi\sqrt{n_1^2\sin^2\theta_1-n_2^2}}",
             "全反射时，离开界面的法向距离达到 ℓᴇ，倏逝场的振幅便降至界面值的 1/e。刚超过临界角时穿透较深。"),
        ),
        "取 n₁ = 1.50、n₂ = 1.00，先用 p 偏振扫过 33.7° 附近的反射谷，再越过约 41.8° 的全反射临界角。",
    ),
    "film": Lesson(
        "在玻璃上加一层透明薄膜，可以让选定波长的反射几乎消失。",
        "一部分光在薄膜上表面反射，另一部分光进入薄膜并经下表面返回。"
        "调整膜厚能使反射波相消。进一步匹配折射率，可以让两界面的反射振幅也相互匹配。",
        (
            (r"r=\frac{r_{01}+r_{12}e^{2i\beta}}{1+r_{01}r_{12}e^{2i\beta}},\qquad R=|r|^2",
             "r₀₁、r₁₂ 分别为上、下界面的振幅反射系数。正入射时单程膜内相位 β = 2πnd/λ。"),
            (r"n=\sqrt{n_0n_{\rm s}},\qquad d=\frac{\lambda}{4n}",
             "第一阶减反条件同时约束折射率 n 和厚度 d。本实验入射端为空气，玻璃基底折射率为 1.52。"),
            (r"\Delta d=\frac{\lambda}{2n}",
             "固定波长，膜厚每增加 Δd，往返相位就增加 2π。沿膜厚方向量两个相邻反射谷的距离，可以检验这个周期。"),
        ),
        "在 532 nm 下取膜折射率 1.23、厚度 108 nm。观察反射谱的谷底，再增加膜厚，谷底会移向长波方向。",
    ),
    "double": Lesson(
        "双缝在屏上形成一串近等间距的细条纹。细条纹的亮度受更宽的单缝衍射包络调制。",
        "缝中心距决定来自两缝的光何处同相。每条缝又有有限宽度，缝内不同位置发出的光也会相消。"
        "当干涉亮纹恰逢单缝暗纹，即使两缝同相，该级亮纹也会消失。",
        (
            (r"I(x)\propto {\rm sinc}^2\!\left(\frac{\pi ax}{\lambda L}\right)"
             r"\left[1+C(x)\cos\!\left(\frac{2\pi dx}{\lambda L}\right)\right]",
             "a 为缝宽，d 为缝中心距，L 为屏距。sinc(u) = sin(u)/u。C 含两缝强度比与相干性，"
             "其绝对值给出局部条纹可见度。"),
            (r"\Delta x=\frac{\lambda L}{d},\qquad x_{\rm min,1}=\frac{\lambda L}{a}",
             "在傍轴远场，Δx 是相邻干涉级次的间距。第一处包络零点与中心相距 λL/a。"),
            (r"\frac{x_{\rm min,1}}{\Delta x}=\frac{d}{a}",
             "把中心到第一个包络零点的距离换算成条纹间距。比值恰为整数时，该级的干涉亮纹落在包络零点上。"),
        ),
        "保持等强单色照明，取缝宽 0.060 mm、中心距 0.180 mm。第三级亮纹恰好落在第一个包络零点上。",
    ),
    "michelson": Lesson(
        "平移一面反射镜时，中心探测器的读数在亮与暗之间往复变化。两臂稍有倾斜时，还能看见整组条纹移动。",
        "分束镜分出的两束光分别在两臂往返，再在同一个端口相遇。"
        "镜子每移动一段距离，光在去程和回程中各多走这段距离。镜面倾斜使不同屏上位置另有不同的光程差。",
        (
            (r"\Delta(x)\simeq 2s+2\alpha x",
             "s 是镜面位移，α 是镜面小倾角，计算时以弧度代入。x 从中心探测点量起。"),
            (r"\frac{I}{I_0}=\frac{1+\cos(2\pi\Delta/\lambda)}{2}",
             "两束光等强，初始中心取明亮端口。光程差每改变一个波长，探测器便完成一个明暗周期。"),
            (r"N=\frac{2|\Delta s|}{\lambda},\qquad \Lambda_x=\frac{\lambda}{2|\alpha|}",
             "N 是固定点在移镜过程中经历的周期数。镜面有小倾角 α 时，Λₓ 则是同一时刻屏上相邻亮纹的间距。"),
        ),
        "把波长设为 600 nm。将镜面从 0 移到 0.150 μm，中心由亮变暗。继续移到 0.300 μm，中心重新变亮。",
    ),
    "newton": Lesson(
        "平凸透镜与玻璃板接触时，反射光中心出现暗斑，周围环绕一圈圈越来越密的明暗纹。",
        "空气膜厚度从接触点向外增加。两束反射光中有一束在从低折射率侧向高折射率侧反射时多出半个周期的相位。"
        "中心膜厚为零，两束反射光因此相消。相同膜厚的位置围成一圈。",
        (
            (r"t(r)\simeq h+\frac{r^2}{2R},\qquad \frac{I}{I_0}=\sin^2\!\left(\frac{2\pi t}{\lambda}\right)",
             "R 为透镜曲率半径，h 是中心间隙，r 是屏上到环心的距离。"),
            (r"r_m^2=m\lambda R\qquad(h=0)",
             "接触时，第 m 级暗环的半径平方与级次成正比。m = 0 对应中心暗斑。"),
            (r"D_{m+p}^2-D_m^2=4p\lambda R",
             "D 是暗环直径，p 是两道暗环的级次差。由同一张图读出两个直径作平方差，均匀的中心间隙项便抵消。"),
        ),
        "把波长设为 600 nm，从接触起将中心间隙调至 0.150 μm。此时往返膜厚等于半个波长，中心第一次变亮。",
    ),
    "fp": Lesson(
        "两块平行反射镜只让某些传播方向的光强烈透过。在透镜焦平面上，这些方向对应一系列同心圆。",
        "每多往返一次，透射光就多积累一段相位。往返相位为整周时，各束光相长。"
        "镜面反射率越高，参与叠加的往返次数越多，偏离共振后透射率就下降得越快。",
        (
            (r"\delta=\frac{4\pi L\cos\theta}{\lambda},\qquad \delta_m=2\pi m",
             "L 是空气腔的镜面间距，θ 是腔内传播方向与法线的夹角。相同 θ 的光形成同一级圆环。"),
            (r"T=\left[1+\frac{4R}{(1-R)^2}\sin^2\!\left(\frac{\delta}{2}\right)\right]^{-1}",
             "R 是单面镜的功率反射率。两面镜相同且无损时，共振峰值为 1。"),
            (r"\Delta\nu_{\rm FSR}=\frac{c}{2L}",
             "正入射时，相邻纵向共振的频率间隔是光在空气腔内往返时间的倒数。腔长加倍，自由光谱范围减半。"),
        ),
        "把镜面反射率从 0.40 增至 0.90。观察同一级透射峰变窄，同时峰顶保持不变。",
    ),
    "fresnel": Lesson(
        "改变接收屏到单缝的距离，近场中较复杂的起伏会逐渐接近宽中央亮瓣与两侧弱亮瓣的远场图样。",
        "屏离狭缝较近时，缝内各点到达屏面的光程差含有不可忽略的二次项。"
        "屏距增加后，这个相位变化相对于一个周期变小，远场近似逐渐成立。",
        (
            (r"N_{\rm F}=\frac{(a/2)^2}{\lambda z}",
             "a 为单缝全宽，z 为屏距。此处以半缝宽定义菲涅尔数，远场要求它远小于 1。"),
            (r"\frac{I_{\rm far}(x)}{I_{\rm far}(0)}=\left(\frac{\sin u}{u}\right)^2,\qquad "
             r"u=\frac{\pi ax}{\lambda z}",
             "中央峰对应 u = 0，此时取极限 1。两条曲线分别按各自峰值归一化，便于比较形状。"),
            (r"\Delta\phi_{\rm edge}=\frac{\pi (a/2)^2}{\lambda z}=\pi N_{\rm F}",
             "对于轴上观察点，傍轴展开中的二次相位从缝中心到边缘变化这么多弧度。它远小于 1 时，忽略这项所致的误差很小。"),
        ),
        "保留默认波长和缝宽，逐渐把屏距从 100 mm 增至 1500 mm。菲涅尔数下降，两条曲线在中央亮瓣内逐渐重合。",
    ),
    "grating": Lesson(
        "在相同背景包络里，增加受照的缝数会使光栅主峰变尖。主峰的位置主要由光栅周期决定。",
        "当相邻缝发出的光相差整周时，所有缝的贡献都同相。角度略微偏移，相位差会逐缝积累。"
        "缝数越多，越小的角度变化就足以使来自不同缝的光相消。",
        (
            (r"d\sin\theta_m=m\lambda",
             "d 是光栅周期，θₘ 是第 m 级干涉主峰的方向。有限缝宽的衍射包络决定该级能有多亮。"),
            (r"\frac{I}{I_0}={\rm sinc}^2(\alpha)\left(\frac{\sin N\beta}{N\sin\beta}\right)^2",
             "α = πa sinθ/λ，β = πd sinθ/λ，a 为缝宽，N 为缝数。sinc(u) = sin(u)/u。"
             "在主峰处，括号内因子的平方取极限 1。"),
            (r"\left|\sin\theta_{\rm zero}-\sin\theta_m\right|=\frac{\lambda}{Nd}\quad(N\geq 2)",
             "从多缝干涉的主峰方向到它一侧的第一个干涉零点，正弦角之差随缝数增大而缩小。观察时选择没有被单缝包络压掉的主峰。"),
        ),
        "保持周期 22 μm 和缝宽 5 μm，把受照缝数从 3 增至 12。一级主峰变窄，其中心角度保持不变。",
    ),
    "airy": Lesson(
        "理想圆孔也会把一个点光源成像为带有暗环的光斑。两个点靠近时，两个光斑会重叠。",
        "有限孔径使来自各处的波在焦面叠加，形成艾里斑。这里的两个点源彼此非相干，叠加的是光强。"
        "按照瑞利判据，一个亮斑的中心落在另一个亮斑的第一暗环上时，两点恰可分辨。",
        (
            (r"\frac{I(r)}{I(0)}=\left[\frac{2J_1(u)}{u}\right]^2,\qquad "
             r"u=\frac{2\pi\,{\rm NA}\,r}{\lambda}",
             "r 是距单个点像中心的距离，J₁ 为一阶贝塞尔函数。中心取极限 1。"),
            (r"d_{\rm R}\simeq\frac{0.61\lambda}{{\rm NA}}",
             "NA 是数值孔径。在本实验的单位放大率下，瑞利点距等于单个艾里斑的第一暗环半径。"),
            (r"I(x)=\frac{1}{2}h(x-s/2)+\frac{1}{2}h(x+s/2)",
             "h 是单个点源的中心强度剖面。将两份剖面左右移开半个点距 s/2 再相加，便能预测两峰中间仍剩多少光。"),
        ),
        "取 600 nm、数值孔径 0.20。将点距从零调至约 1.85 μm，中心剖面出现两个峰，峰间仍有光强。",
    ),
    "abbe": Lesson(
        "在两片透镜之间挡住部分频谱亮点，原本的方格可以变成一组条纹，也可以变成均匀亮场。",
        "第一片透镜把物体分解为不同方向和周期的空间频率分量。频谱面光阑选择能通过的分量，"
        "第二片透镜再让它们相干叠加。只放过水平一排频点时，像的亮度只沿水平方向变化，条纹便沿竖直方向延伸。",
        (
            (r"A_{\rm pass}(f_x,f_y)=H(f_x,f_y)\,\mathcal{F}\{U_{\rm obj}\}",
             "U 表示复振幅，H 为频谱光阑的透射函数。频谱图使用对数显示，以便看见较弱的高阶分量。"),
            (r"I_{\rm img}=\left|\mathcal{F}^{-1}\{A_{\rm pass}\}\right|^2",
             "对通过的频谱作逆变换得到像面复振幅，再取模平方得到光强。图像已校正倒像方向。"),
            (r"f_1=\frac{1}{p},\qquad f_{11}=\frac{\sqrt{2}}{p}",
             "方格周期为 p 时，离零级最近的水平、竖直一级频点位于半径 f₁ 处，最近的对角频点位于半径 f₁₁ 处。两者可用圆形光阑依次选通。"),
        ),
        "保留默认网格和截止频率。先选择“只留零级”得到均匀亮场，再选择“只留水平一排”，观察竖条纹出现。",
    ),
    "waveplate": Lesson(
        "水平线偏振光通过一片波片后，电场端点可以沿直线、椭圆或圆运动。",
        "波片把入射电场分解到快轴和慢轴上，并使两个分量积累不同相位。"
        "它们重新叠加时，振幅比与相位差共同决定偏振椭圆。检偏器透过电场在自身透光轴上的投影。",
        (
            (r"\mathbf{E}_{\rm out}=E_u\,\mathbf{u}+e^{i\delta}E_v\,\mathbf{v}",
             "u、v 是快慢轴的单位矢量，Eᵤ、Eᵥ 是入射电场在两轴上的分量，δ 是相位延迟。"),
            (r"\frac{I(\eta)}{I_{\rm in}}=\frac{|E_x\cos\eta+E_y\sin\eta|^2}{|E_x|^2+|E_y|^2}",
             "η 为检偏器角度，Eₓ、Eᵧ 是出射复电场的两个分量。理想波片没有吸收。"),
            (r"\frac{I_{\rm max}-I_{\rm min}}{I_{\rm max}+I_{\rm min}}"
             r"=\sqrt{1-s_3^2}",
             "对本实验的完全偏振光，s₃ 是面板上的归一化 S₃。取检偏器角扫描的最大和最小透过率，可以从强度对比度独立验证 |s₃|。"),
        ),
        "把快轴调到 45°、相位延迟调到 90°。两分量等幅且相差四分之一周期，电场端点画圆，旋转检偏器时透过率恒为 0.5。",
    ),
    "crystal": Lesson(
        "在单轴晶体中，给定传播方向通常允许两个折射率。沿光轴传播时，两者相等。",
        "用垂直于波矢的平面穿过折射率椭球的中心，得到一个椭圆截面。"
        "两条主半轴给出两种本征偏振的折射率。转动波矢，其中一条主半轴保持不变，另一条随截面方向改变。",
        (
            (r"n_{\rm ord}(\theta)=n_o",
             "寻常光的折射率等于主折射率 nₒ，与传播角度无关。"),
            (r"\frac{1}{n_{\rm ext}^2(\theta)}=\frac{\cos^2\theta}{n_o^2}+\frac{\sin^2\theta}{n_e^2}",
             "θ 是波矢与光轴的夹角。nₑ 是垂直光轴传播时非寻常光的折射率。"),
            (r"\Delta\phi=\frac{2\pi L}{\lambda_0}\left[n_{\rm ext}(\theta)-n_o\right]",
             "把两种本征波在同一波法线方向推进相同距离 L，折射率差就转化为相对相位。用两项折射率读数可以预测给定厚度的相位延迟。"),
        ),
        "取 nₒ = 1.65、nₑ = 1.48，将角度从 0° 调至 90°。起初截面为圆，随后两个半轴分开，非寻常光折射率降至 1.48。",
    ),
}
