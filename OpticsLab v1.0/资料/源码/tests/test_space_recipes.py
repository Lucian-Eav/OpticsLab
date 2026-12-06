"""Compare camera readings on buildable benches to independent physical predictions."""
from dataclasses import replace
import unittest

import numpy as np
from scipy.signal import find_peaks
from scipy.special import fresnel

from src import axis_model
from src.experiments import THEMES
from src import space_recipes as recipes
from src.space_model import Scene, validate
from src.space_solver import trace


# Also consumed by tools/report_space_coverage.py, only after tests pass.
MEASUREMENTS = {}


def changed(scene, element, **values):
    e = scene.elements[element]
    pose = {k: v for k, v in values.items() if k in ('position', 'yaw_deg', 'pitch_deg', 'roll_deg')}
    setting = {k: v for k, v in values.items() if k not in pose}
    out = list(scene.elements)
    out[element] = replace(e, **pose, params={**e.params, **setting})
    return Scene(tuple(out))


def camera(scene, index=-1):
    validate(scene)
    return trace(scene, scene.elements[index].id)


def line(result):
    n = len(result.intensity)
    x = (np.arange(n) - (n-1)/2) * result.width_mm/n
    row = result.intensity[n//2]
    return x, row / row.max()


def first_peak(result, interval):
    x, row = line(result)
    region = (x > interval[0]) & (x < interval[1])
    return float(x[region][np.argmax(row[region])])


def axis(title):
    return recipes.RECIPES[title]()


class RecipeBenchTests(unittest.TestCase):
    def record(self, name, text):
        MEASUREMENTS[name] = (self._testMethodName, text)

    def test_legacy_catalog_and_axial_positions(self):
        keys = [exp.key for theme in THEMES for exp in theme.experiments]
        self.assertEqual(len(keys), 61)
        self.assertCountEqual(keys, recipes.COVERAGE)
        for status, recipe, detail in recipes.COVERAGE.values():
            self.assertTrue(detail)
            self.assertEqual(status == recipes.DEDICATED, recipe is None)
            if recipe:
                self.assertIn(recipe, recipes.RECIPES)
        for name, make in recipes.RECIPES.items():
            scene = make()
            self.assertEqual(scene, Scene.from_json(scene.to_json()), name)
            if name in axis_model.PRESETS:
                old = axis_model.PRESETS[name]().ordered()
                z = [e.z_mm for e in old]
                x = [e.position[0] for e in scene.elements]
                self.assertEqual(len(x), len(z))
                self.assertTrue(np.all(np.diff(x) > 0))
                np.testing.assert_allclose(np.subtract(x, x[0]), np.subtract(z, z[0]), atol=.010001)

    def test_image_inversion_and_magnification(self):
        name = '单透镜成像'
        result = camera(axis(name))
        x, _ = line(result)
        def mean_region(x0, x1, y0, y1):
            return result.intensity[np.ix_((x>y0)&(x<y1), (x>x0)&(x<x1))].mean()
        a = mean_region(.36,.47,.40,.62)/mean_region(.36,.47,.96,1.1)
        b = mean_region(-.26,-.12,-.74,-.61)/mean_region(-.26,-.12,.61,.74)
        self.assertGreater(min(a,b), 6)
        self.record(name, f'物距 150、像距 300 mm，按 M = −2 预测的两处 F 笔画与空区强度比分别为 {a:.1f}、{b:.1f}，均须 > 6。')

    def test_young_fringe_spacing(self):
        name = '双缝衍射'
        peak = first_peak(camera(axis(name)), (.25,.65))
        predicted = .000532*250/.30
        self.assertAlmostEqual(peak, predicted, delta=.035)
        self.record(name, f'首侧峰 {peak:.4f} mm，λL/d = {predicted:.4f} mm，允许差 0.035 mm。')

    def test_four_f_filter_reduces_power_and_detail(self):
        name = '4f 空间滤波'
        scene = axis(name)
        opened = camera(changed(scene,3,diameter_mm=2.40))
        filtered = camera(changed(scene,3,diameter_mm=.18))
        ratio = filtered.power/opened.power
        def high_freq(result):
            # Power-normalized image gradient measures the contrast in fine edges.
            image = result.intensity/result.intensity.sum()
            return sum(np.square(d).sum() for d in np.gradient(image))
        detail = high_freq(filtered)/high_freq(opened)
        self.assertTrue(.1 < ratio < .93)
        self.assertLess(detail,.75)
        self.record(name, f'将共焦面孔径从 2.4 收至 0.18 mm，像面功率比 {ratio:.3f}（须 < 0.93），归一化像的梯度能量比 {detail:.3f}（须 < 0.75）。')

    def test_malus_intermediate_probe(self):
        name = '偏振片与双相机'
        scene = axis(name)
        incoming = camera(scene, 2).power
        ratios = [camera(changed(scene,3,axis_deg=deg)).power/incoming for deg in (0,45,60,90)]
        np.testing.assert_allclose(ratios,[1,.5,.25,0],atol=.001)
        self.record(name, f'末端功率/中途探针功率随检偏角 0、45、60、90° = {", ".join(f"{r:.3f}" for r in ratios)}；与 cos²θ 绝对差须 < 0.001。')

    def test_slit_near_far_fresnel_integrals(self):
        name = '单缝近场与远场'
        scene = axis(name)
        errors = []
        for screen,z in [(2,10.),(-1,300.)]:
            result = camera(scene,screen)
            x, row = line(result)
            # Exact scalar paraxial integral, infinite plane wave on an isolated slit.
            angles = np.sqrt(2/(.000532*z))
            s1,c1 = fresnel((x-.09)*angles)
            s2,c2 = fresnel((x+.09)*angles)
            theory = (s2-s1)**2+(c2-c1)**2
            near = abs(x) < (.35 if z==10. else 1.5)
            error = np.sqrt(np.mean((row[near] - theory[near]/theory.max())**2))
            self.assertLess(error,.09)
            errors.append(error)
        self.record(name, f'距缝 10 / 300 mm 的中心剖面与独立菲涅耳积分的归一化 RMS 差为 {errors[0]:.4f} / {errors[1]:.4f}，均须 < 0.09。')

    def test_airy_first_dark_ring(self):
        name = '圆孔的焦面衍射'
        x,row = line(camera(axis(name)))
        u = (x>.115)&(x<.20)
        null = x[u][np.argmin(row[u])]
        self.assertAlmostEqual(null,1.22*.000532*150/.6,delta=.015)
        self.record(name, f'圆瞳第一暗环半径 {null:.4f} mm，1.22λf/D = 0.1623 mm，允许差 0.015 mm。')

    def test_talbot_revival_and_half_period_shift(self):
        name = '光栅泰伯自成像'
        scene = axis(name)
        zt = 2*.20**2/.000532
        x,row = line(camera(scene,2))
        origin = scene.elements[1].position[0]
        full = line(camera(scene))[1]
        half = line(camera(changed(scene,-1,position=(origin+zt/2,0,42))))[1]
        center = abs(x)<.50
        corr = lambda a,b: np.corrcoef(a[center],b[center])[0,1]
        cf, ch = corr(row,full), corr(row,half)
        self.assertGreater(cf,.88)
        self.assertLess(ch,-.75)
        self.record(name, f'栅距 0.20 mm，整泰伯距离 {zt:.3f} mm。中心五周期和栅面强度的相关系数在整、半泰伯面分别为 {cf:.3f}、{ch:.3f}，须 > 0.88、< −0.75。')

    def test_quarter_wave_analyser_rotation(self):
        name = '四分之一波片与检偏'
        scene = axis(name)
        p = [camera(changed(scene,2,axis_deg=d)).power for d in (0,30,60,90)]
        rotated = camera(changed(changed(scene,1,retardance_deg=180),2,axis_deg=90)).power
        np.testing.assert_allclose(p,.5,atol=.002)
        self.assertAlmostEqual(rotated,1,delta=.002)
        self.record(name, f'快轴 45°，延迟 90° 时四个检偏角的功率为 {min(p):.4f} 至 {max(p):.4f}（目标 0.5）；改为半波片，交叉检偏功率 {rotated:.4f}（目标 1），允许差 0.002。')

    def test_michelson_moving_return_mirror(self):
        name = recipes.MICHELSON
        scene = axis(name)
        xs = [70+j*.000532/4 for j in range(3)]
        readings = [camera(changed(scene,2,position=(x,0,75))) for x in xs]
        p = [r.power for r in readings]
        self.assertTrue(all(r.arrivals==2 for r in readings))
        self.assertAlmostEqual(abs(readings[1].paths_mm[0]-readings[1].paths_mm[1]),.000532/2,places=9)
        self.assertLess(min(p[:2]),.001)
        self.assertGreater(max(p[:2]),.995)
        self.assertAlmostEqual(p[0],p[2],delta=.001)
        # A 0.025° tilt gives fringes normal to the tilted arm, spacing λ/(2 sin α).
        tilted = camera(changed(scene,2,yaw_deg=.025))
        x, row = line(tilted)
        column = tilted.intensity[:,len(row)//2]
        central = [v[(v > -.80) & (v < .80)] for v in (x[find_peaks(row)[0]], x[find_peaks(column)[0]])]
        positions = max(central, key=len)
        pitch = np.median(np.diff(positions))
        self.assertAlmostEqual(pitch,.000532/(2*np.sin(np.deg2rad(.025))),delta=.05)
        self.record(name, f'三维折返端镜位移 0 / 0.133 / 0.266 µm 时单端功率 {p[0]:.4f} / {p[1]:.4f} / {p[2]:.4f}，中间光程差 0.266 µm。倾镜 0.025° 时条纹距 {pitch:.3f} mm，预期 0.610 ± 0.050 mm。')

    def test_grating_dispersion(self):
        name = recipes.SPECTRUM
        scene = axis(name)
        peaks = []
        for wave in (450,532,650):
            expected = wave*1e-6*120/.16
            p = first_peak(camera(changed(scene,0,wavelength_nm=wave)),(.75*expected,1.25*expected))
            self.assertAlmostEqual(p,expected,delta=.015)
            peaks.append(p)
        self.record(name, f'450 / 532 / 650 nm 一级峰位置为 {peaks[0]:.3f} / {peaks[1]:.3f} / {peaks[2]:.3f} mm。各点与 λf/d 的偏差须 < 0.015 mm。')

    def test_bandpass_and_optical_density(self):
        name = recipes.FILTER
        scene = axis(name)
        reference = camera(scene,1).power
        p = [camera(changed(scene,0,wavelength_nm=w)).power/reference for w in (532,542,552)]
        np.testing.assert_allclose(p,[.08,.04,.005],atol=.0003)
        self.record(name, f'峰值透射率 0.8 的 20 nm 通带与 OD 1 串联，失谐 0 / 10 / 20 nm 的透射率为 {p[0]:.4f} / {p[1]:.4f} / {p[2]:.4f}，允许绝对差 0.0003。')

    def test_two_quarter_wave_plates(self):
        name = recipes.COMPENSATOR
        scene = axis(name)
        p = [camera(changed(scene,2,retardance_deg=r)).power for r in (90,0,-90)]
        np.testing.assert_allclose(p,[1,.5,0],atol=.001)
        self.record(name, f'同轴延迟 90° + (90°, 0°, −90°) 后的垂直检偏功率依次为 {p[0]:.4f}、{p[1]:.4f}、{p[2]:.4f}，与 1 / 0.5 / 0 允许差 0.001。')

    def test_six_polarization_projections(self):
        name = recipes.POLARIMETRY
        scene = axis(name)
        p = [camera(changed(changed(scene,2,retardance_deg=q,axis_deg=45),3,axis_deg=a)).power
             for q,a in ((0,0),(0,90),(0,45),(0,-45),(90,0),(90,90))]
        np.testing.assert_allclose(p,[.5,.5,.5,.5,0,1],atol=.001)
        self.record(name, f'制备圆偏振并依次测 H/V、±45° 和互补圆投影，六次功率为 {", ".join(f"{v:.3f}" for v in p)}，各对之和须为 1 ± 0.002。')

    def test_zone_plate_chromatic_focus(self):
        name = recipes.ZONE
        scene = axis(name)
        found = []
        for wave in (470,620):
            focus = 100*532/wave
            positions = focus*np.array([.90,.95,1,1.05,1.10])
            def central_peak(distance):
                r = camera(changed(changed(scene,0,wavelength_nm=wave),-1,position=(float(-70+distance),0,42)))
                return r.intensity[len(r.intensity)//2,len(r.intensity)//2]
            values = [central_peak(z) for z in positions]
            best = np.argmax(values)
            self.assertLess(abs(positions[best]/focus-1),.051)
            self.assertGreater(values[best],1.8*max(values[0],values[-1]))
            found.append(positions[best])
        self.record(name, f'470 / 620 nm 轴向五点扫描的最亮位置为 {found[0]:.2f} / {found[1]:.2f} mm，与 f₀λ₀/λ 相差须 < 5.1%，并高于两端离焦强度的 1.8 倍。')

    def test_poisson_spot_within_shadow(self):
        name = recipes.POISSON
        scene = axis(name)
        r = camera(scene)
        x,row = line(r)
        ring = (x>.03)&(x<.10)
        peak_to_ring = row[abs(x)<.012].mean()/row[ring].min()
        bare = camera(Scene((scene.elements[0], scene.elements[-1])))
        n, m = len(r.intensity)//2, len(bare.intensity)//2
        transmission = r.intensity[n,n]/bare.intensity[m,m]
        self.assertGreater(peak_to_ring,3)
        self.assertTrue(.40 < transmission < 1.15)
        self.record(name, f'直径 0.8 mm 的圆盘后 100 mm，阴影轴心强度为移走圆盘时的 {transmission:.3f}（宽高斯照明，须在 0.40 至 1.15），轴心与邻近暗环比 {peak_to_ring:.1f}（须 > 3）。')

    def test_abbe_slit_selects_stripe_orientation(self):
        name = recipes.ABBE
        scene = axis(name)
        ratios = []
        for roll in (0,90):
            r = camera(changed(scene,4,roll_deg=roll))
            x,_ = line(r)
            u = abs(x)<.40
            # Compare first-harmonic modulation of the two orthogonal line profiles.
            image = r.intensity[np.ix_(u,u)]
            carrier = np.exp(-2j*np.pi*x[u]/.2)
            energy = [abs(np.sum(image.mean(axis=ax)*carrier)) for ax in (0,1)]
            ratios.append(energy[1]/energy[0])
        self.assertGreater(ratios[0],4)
        self.assertLess(ratios[1],.25)
        self.record(name, f'对像中心 0.8 mm 方区测两个方向的 5 周/mm 调制。狭缝转动 0 / 90° 时，纵横调制幅度比 {ratios[0]:.2f} / {ratios[1]:.3f}，须 > 4 / < 0.25。')

    def test_quarter_wave_antireflection(self):
        name = recipes.ANTIREFLECTION
        scene = axis(name)
        nsub = scene.elements[2].params['n_substrate']
        expected_bare = 4*nsub/(1+nsub)**2
        optimized = camera(scene).power
        bare = camera(changed(scene,2,high_nm=0)).power
        self.assertAlmostEqual(optimized,1.,delta=.001)
        self.assertAlmostEqual(bare,expected_bare,delta=.001)
        self.record(name, f'设计波长 532 nm，基底 n = {nsub:.4f}，裸基底透射 {bare:.5f}（Fresnel 预期 {expected_bare:.5f}），四分之一波膜透射 {optimized:.5f}（预期 1 ± 0.001）。')

    def test_slab_airy_resonance_and_width(self):
        name = recipes.ETALON
        scene = axis(name)
        widths = []
        for n in (2.,3.):
            reflectance = ((n-1)/(n+1))**2
            coefficient = 4*reflectance/(1-reflectance)**2
            fraction = np.array([0.,.12,.25,.50,1.])  # fractions of a resonance period in optical thickness
            p = [camera(changed(scene,2,n_high=n,high_nm=float((4+u)*532/(2*n)))).power for u in fraction]
            pred = 1/(1+coefficient*np.sin(np.pi*fraction)**2)
            np.testing.assert_allclose(p,pred,atol=.001)
            # The half-depth linewidth is defined even for a low-finesse dielectric etalon.
            u = np.arcsin(1/np.sqrt(2+coefficient))/np.pi
            halfway = camera(changed(scene,2,n_high=n,high_nm=float((4+u)*532/(2*n)))).power
            self.assertAlmostEqual(halfway,(p[0]+p[3])/2,delta=.001)
            widths.append(2*u)
        self.assertLess(widths[1],widths[0])
        self.record(name, f'n = 2 / 3，透射随光学厚度扫描共振，五点与 Airy 公式允许差 0.001。归一化半峰深全宽由 {widths[0]:.3f} 缩至 {widths[1]:.3f} 个自由光谱范围。')

    def test_bragg_mirror_stop_and_defect(self):
        name = recipes.BRAGG
        scene = axis(name)
        blocked = camera(scene).power
        q = (2.2/1.45)**12
        expected = 4*q/(1+q)**2
        passed = camera(changed(scene,2,defect_nm=600/(2*1.45))).power
        self.assertAlmostEqual(blocked,expected,delta=.001)
        self.assertAlmostEqual(passed,1.,delta=.001)
        self.record(name, f'600 nm、6 对四分之一波膜，中心透射 {blocked:.5f}（解析 {expected:.5f}），两对称镜之间加半波缺陷后 {passed:.5f}（目标 1 ± 0.001）。')

    def test_optical_rotation_extinction(self):
        name = recipes.ROTATION
        scene = axis(name)
        p = [camera(changed(scene,2,axis_deg=a)).power for a in (0,30,120)]
        np.testing.assert_allclose(p,[.75,1,0],atol=.001)
        self.record(name, f'旋光角 +30°，检偏角 0 / 30 / 120° 的功率为 {p[0]:.4f} / {p[1]:.4f} / {p[2]:.4f}，与 cos²(θ−30°) 允许差 0.001。')


    def test_double_line_spectrum_filter_selection(self):
        name = recipes.DOUBLE_SPECTRUM
        scene = axis(name)
        image = camera(scene)
        x, row = line(image)
        blue = first_peak(image,(.28,.40))
        red = first_peak(image,(.43,.55))
        expected = (.000450*120/.16,.000650*120/.16)
        np.testing.assert_allclose([blue,red],expected,atol=.018)
        valley = row[(x>blue)&(x<red)].min()/min(np.interp([blue,red],x,row))
        self.assertLess(valley,.25)
        filter_elem = recipes._piece('bandpass',-75,center_nm=450,fwhm_nm=40,peak_transmission=.8)
        selected = camera(Scene((*scene.elements[:1],filter_elem,*scene.elements[1:])))
        def at(r,pos):
            u,v = line(r)
            return np.interp(pos,u,v)
        red_blue_ratio = at(selected,red)/at(selected,blue)
        self.assertLess(red_blue_ratio,.025)
        self.record(name, f'同一曝光的 450 / 650 nm 光栅一级峰位 {blue:.4f} / {red:.4f} mm（预期 {expected[0]:.4f} / {expected[1]:.4f} ± 0.018 mm）。谷底/较弱峰 {valley:.3f}，插入 450 nm 带通后红峰/蓝峰 {red_blue_ratio:.4f}。')

    def test_sodium_doublet_visibility_envelope(self):
        name = recipes.SODIUM
        scene = axis(name)
        wave1,wave2 = .000589,.0005896
        disappear = wave1*wave2/(4*(wave2-wave1))
        half_period = (wave1+wave2)/4
        def visibility(stage):
            powers = [camera(changed(scene,2,position=(float(70+stage+v),0,75))).power
                      for v in np.arange(16)*half_period/16]
            return (max(powers)-min(powers))/(max(powers)+min(powers))
        bright, lost, recovered = [visibility(z) for z in (0.,disappear,2*disappear)]
        self.assertGreater(min(bright,recovered),.975)
        self.assertLess(lost,.008)
        self.record(name, f'等功率 589.0 / 589.6 nm，端镜在 0、{disappear:.4f}、{2*disappear:.4f} mm 处微扫一个亮暗周期。可见度分别为 {bright:.3f} / {lost:.3f} / {recovered:.3f}（两侧须 > 0.975，中部须 < 0.008）。')

    def test_polarization_path_markers_and_erasure(self):
        name = recipes.MARKER
        marked = axis(name)
        visible = Scene(tuple(e for e in marked.elements if e.kind!='polarizer'))
        def scan(scene):
            values = [camera(changed(scene,5,phase_deg=deg)).power for deg in (0,90,180,270)]
            return (max(values)-min(values))/(max(values)+min(values)), np.mean(values)
        orthogonal, mean1 = scan(visible)
        erased, mean2 = scan(marked)
        self.assertLess(orthogonal,.001)
        self.assertGreater(erased,.999)
        self.assertAlmostEqual(mean2/mean1,.5,delta=.001)
        self.record(name, f'一臂半波片把两束标记为正交偏振，扫相位时的可见度 {orthogonal:.4f}。合束后插入 45° 检偏器，可见度 {erased:.4f}，平均功率相对值 {mean2/mean1:.4f}（目标 0.5 ± 0.001）。')

    def test_twisted_pixel_matches_independent_64_slice_cell(self):
        from src.experiments.active_polar import transmittance
        name = recipes.TWIST
        values, errors = [], []
        for voltage in (0.,2.,5.):
            measured = camera(recipes.twisted_cell(voltage)).power
            # Legacy instrument uses 64 phase slices in the material, without scene tracing.
            exact = transmittance({'w':532.,'thickness':5.,'analyzer':0},voltage)
            errors.append(abs(measured-exact))
            values.append(measured)
        self.assertLess(max(errors),.015)
        self.assertGreater(values[0],.90)
        self.assertLess(values[-1],.02)
        self.record(name, f'用 24 层波片表示厚 5 µm 的一个像素。0 / 2 / 5 V 对应的取向与延迟给出交叉检偏透射 {values[0]:.3f} / {values[1]:.3f} / {values[2]:.3f}。与原专题 64 层模型的最大绝对差 {max(errors):.4f}（须 < 0.015）。')

    def test_newton_radii_infer_curvature(self):
        name = recipes.NEWTON
        scene = axis(name)
        inferred = []
        for wavelength in (480,632):
            x,row = line(camera(changed(scene,0,wavelength_nm=wavelength)))
            radii = []
            for order in (1,2,3):
                expected = np.sqrt(order*wavelength*1e-6*500)
                sides = []
                for sign in (-1,1):
                    mask = abs(x-sign*expected)<.06
                    sides.append(x[mask][np.argmin(row[mask])])
                r = (sides[1]-sides[0])/2
                self.assertAlmostEqual(r,expected,delta=.012)
                radii.append(r)
            fitted = (radii[2]**2-radii[0]**2)/(2*wavelength*1e-6)
            self.assertAlmostEqual(fitted,500,delta=19)
            inferred.append(fitted)
        self.record(name,f'由两侧暗环直径求半径，再以第 1、3 级的平方差反推曲率。480 / 632 nm 实测 R = {inferred[0]:.1f} / {inferred[1]:.1f} mm，目标 500 ± 19 mm。')

    def test_newton_lift_central_reflectance(self):
        name = recipes.LIFT
        scene = axis(name)
        bare = camera(Scene((scene.elements[0],scene.elements[-1])))
        def center(r):
            return r.intensity[len(r.intensity)//2,len(r.intensity)//2]
        p = [center(camera(changed(scene,1,gap_um=g)))/center(bare) for g in (0,.133,.266)]
        top = ((1.5**2-1)/(1.5**2+1))**2
        np.testing.assert_allclose(p,[0,top,0],atol=.003)
        self.record(name,f'中心间隙在 0 / λ/4 / λ/2 时，中心反射强度相对裸光束为 {p[0]:.4f} / {p[1]:.4f} / {p[2]:.4f}；玻璃—空气—玻璃多光束预期峰值 {top:.4f}，允许差 0.003。')

    def test_wedge_pitch_on_two_slopes(self):
        name = recipes.WEDGE
        scene = axis(name)
        values = []
        for slope in (.8,1.4):
            x,row = line(camera(changed(scene,1,wedge_mrad=slope)))
            period = .532/(2*slope)
            minima = []
            for m in range(4):
                mask = abs(x-m*period)<.18*period
                minima.append(x[mask][row[mask].argmin()])
            np.testing.assert_allclose(np.diff(minima),period,atol=.012)
            values.append(np.mean(np.diff(minima)))
        self.record(name, f'0.8 / 1.4 mrad 气楔在 532 nm 的平均暗纹间隔 {values[0]:.4f} / {values[1]:.4f} mm。各间距与 λ/(2α) 的偏差须 < 0.012 mm。')

    def test_wedge_thickness_difference(self):
        name = recipes.WEDGE_THICKNESS
        x,row = line(camera(axis(name)))
        period = .532/(2*1.4)
        endpoints=[]
        for m in (1,4):
            mask = abs(x-m*period)<.20*period
            endpoints.append(x[mask][np.argmin(row[mask])])
        dt = (endpoints[1]-endpoints[0])*1.4
        self.assertAlmostEqual(dt,3*.532/2,delta=.015)
        self.record(name,f'测第 1、4 条暗纹的位置 {endpoints[0]:.4f}、{endpoints[1]:.4f} mm。按实测距离和楔角算膜厚差 {dt:.4f} µm，按三个半波计数为 0.7980 ± 0.015 µm。')

    def test_brewster_reflection_and_snell_direction(self):
        name = recipes.BREWSTER
        scene = axis(name)
        s = camera(scene)
        p = camera(changed(scene,0,polarization_deg=0))
        t = camera(changed(scene,0,polarization_deg=0),2)
        expected_s = ((1-1.5**2)/(1+1.5**2))**2
        self.assertAlmostEqual(s.power,expected_s,delta=.002)
        self.assertLess(p.power,.00001)
        self.assertAlmostEqual(t.power,1,delta=.002)
        for angle in (35,55):
            off = recipes.brewster(angle)
            ref, trans = camera(off), camera(off,2)
            self.assertAlmostEqual(ref.power+trans.power,1.,delta=.003)
            segment = trans.routes[0][-1]
            direction = np.subtract(segment.end,segment.start)
            theta = angle-np.rad2deg(np.arctan2(direction[1],direction[0]))
            self.assertAlmostEqual(np.sin(np.deg2rad(angle)),1.5*np.sin(np.deg2rad(theta)),places=6)
        self.record(name,f'布儒斯特角 56.310°，s / p 反射功率 {s.power:.5f} / {p.power:.5f}，p 透射 {t.power:.5f}。35° 与 55° 时另验 Snell 定律（10⁻⁶）及两端功率和（±0.003）。')

    def test_tir_rhomb_retardance_analyzed(self):
        name = recipes.RHOMB
        scene = axis(name)
        projections = [camera(changed(scene,3,axis_deg=a)).power for a in (0,45,90,135)]
        np.testing.assert_allclose(projections,.5,atol=.002)
        analyzer = scene.elements[3]
        x,y,z = analyzer.position
        quarter = recipes._piece('waveplate',x-10,y,z,axis_deg=45,retardance_deg=90)
        chain = Scene((*scene.elements[:3],quarter,*scene.elements[3:]))
        pair = [camera(changed(chain,4,axis_deg=a)).power for a in (0,90)]
        np.testing.assert_allclose(sorted(pair),[0,1],atol=.002)
        self.record(name,f'两次 50.22945° 全反射后四个线偏振投影 {min(projections):.4f} 至 {max(projections):.4f}。加四分之一波片后的正交投影 {pair[0]:.4f} / {pair[1]:.4f}（须为 0、1 ± 0.002），两束偏振分量相差四分之一周期。')

    def test_film_thickness_from_adjacent_transmission_peaks(self):
        name = recipes.FILM_THICKNESS
        scene = axis(name)
        wavelengths = np.arange(480, 606, 2)
        signals = [camera(changed(scene, 0, wavelength_nm=int(w))).power for w in wavelengths]
        maxima, _ = find_peaks(signals, prominence=.01)
        self.assertEqual(len(maxima), 2)
        a, b = wavelengths[maxima]
        thickness = a*b/(2*1.5*(b-a))
        self.assertAlmostEqual(thickness, 1330., delta=30.)
        self.record(name, f'按 2 nm 间隔扫描，在 {a}、{b} nm 测得相邻透射极大。由 1/λ 的周期反推膜厚 {thickness:.1f} nm，设定值为 1330 ± 30 nm。')

    def test_directional_coupling_and_complete_transfer(self):
        name = recipes.COUPLER
        scene = axis(name)
        values = []
        for length in (2.5, 5., 10., 20.):
            bench = changed(scene, 1, length_mm=length)
            through, cross = (camera(bench, i).power for i in (2, 3))
            expected = np.sin(np.pi*length/(2*10.))**2
            np.testing.assert_allclose([through, cross], [1-expected, expected], atol=.002)
            values.append(cross)
        self.record(name, f'耦合长度 10 mm。作用长度 2.5 / 5 / 10 / 20 mm 的交叉端功率为 {", ".join(f"{p:.3f}" for p in values)}。两端均与耦合模理论的 cos²、sin² 相差小于 0.002。')

    def test_ring_critical_drop_and_loaded_linewidth(self):
        name = recipes.RING
        scene = axis(name)
        at_resonance = [camera(scene, i).power for i in (2, 3)]
        np.testing.assert_allclose(at_resonance, [0,1], atol=.002)
        away = [camera(changed(scene,0,wavelength_nm=560),i).power for i in (2,3)]
        self.assertGreater(away[0],.98)
        lossy = changed(scene,1,t1=.81,t2=.90,roundtrip_power=.81)
        through, drop = [camera(lossy,i).power for i in (2,3)]
        expected = (1-.81**2)*(1-.9**2)*.9/(1-.81*.9*.9)**2
        np.testing.assert_allclose([through,drop],[0,expected],atol=.002)
        def width(t1):
            chip = changed(scene,1,t1=t1)
            peak = camera(chip,3).power
            # Both half-maximum crossings bracket the isolated m=50 resonance.
            from scipy.optimize import brentq
            def half(w):
                return camera(changed(chip,0,wavelength_nm=float(w)),3).power - peak/2
            return brentq(half,532,536)-brentq(half,528,532)
        narrow, broad = width(.95), width(.80)
        self.assertGreater(broad/narrow,1.8)
        self.record(name, f'532 nm 无损临界环的直通/下载端为 {at_resonance[0]:.3f} / {at_resonance[1]:.3f}。加入损耗并重设临界耦合，下载 {drop:.3f}，环内耗散 {1-through-drop:.3f}。改变输入耦合使下载峰半高全宽从 {narrow:.3f} 增至 {broad:.3f} nm。')
