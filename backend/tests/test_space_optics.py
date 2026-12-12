"""Measure new free-space elements at the detector through the public solver."""
from dataclasses import replace
import unittest

import numpy as np

from src.space_model import Scene, new_element
from src.space_solver import trace


def optic(kind, x, *, roll=0., **params):
    element = new_element(kind, (x, 0., 42.))
    return replace(element, roll_deg=roll, params={**element.params, **params})


def detector(parts):
    result = trace(Scene(tuple(parts)))
    if result.intensity is None or not result.arrivals:
        raise AssertionError(result.message)
    n = len(result.intensity)
    x = (np.arange(n) - (n-1)/2) * result.width_mm/n
    return result, x


class SpaceOpticsTests(unittest.TestCase):
    def test_bandpass_half_power_width_peak_and_nd(self):
        def power(wave, filters=()):
            return detector([optic("source", -8, wavelength_nm=wave), *filters,
                             optic("camera", 30, width_mm=8.)])[0].power

        for wave, width, ratio in [(532., 20., .8), (542., 20., .4),
                                   (522., 20., .4), (542., 10., .05)]:
            with self.subTest(wave=wave, width=width):
                bp = optic("bandpass", 0, center_nm=532., fwhm_nm=width,
                           peak_transmission=.8)
                self.assertAlmostEqual(power(wave, [bp])/power(wave), ratio, delta=1e-5)
        nd1, nd2 = optic("nd_filter", 0, od=.3), optic("nd_filter", 5, od=.7)
        self.assertAlmostEqual(power(632., [nd1, nd2])/power(632.), .1, delta=1e-5)

    def test_filter_scales_diffracted_slit_image_and_transmitted_power(self):
        source = optic("source", -12, wavelength_nm=542.)
        slit = optic("slit", 0, width_mm=.16)
        screen = optic("camera", 150, width_mm=4.)
        # Inserting a fully open filter gives both cases the same sampling planes.
        bp = optic("bandpass", -4, center_nm=542., fwhm_nm=20., peak_transmission=1.)
        ref, _ = detector([source, bp, slit, screen])
        half = replace(bp, params={**bp.params, "center_nm": 532., "peak_transmission": .8})
        out, x = detector([source, half, slit, screen])
        self.assertAlmostEqual(out.power/ref.power, .4, delta=3e-4)
        np.testing.assert_allclose(out.intensity, .4*ref.intensity, atol=1e-6, rtol=1e-4)
        narrow_slit = replace(slit, params={**slit.params, "width_mm": .12})
        narrow, _ = detector([source, half, narrow_slit, screen])
        for width, image in ((.16, out.intensity), (.12, narrow.intensity)):
            row = image[len(image)//2]
            minimum = 542e-6*150./width
            nearby = (x > .75*minimum) & (x < 1.25*minimum)
            self.assertAlmostEqual(x[nearby][np.argmin(row[nearby])], minimum, delta=.035)
            self.assertLess(row[nearby].min(), .04*row.max())

    def test_grating_orders_period_roll_and_duty(self):
        wavelength, f = .000532, 110.
        for period, roll, duty in ((.08, 0., .5), (.12, 35., .5), (.16, 90., .25)):
            with self.subTest(period=period, roll=roll, duty=duty):
                out, x = detector([
                    optic("source", -20, waist_mm=.55),
                    optic("grating", 0, period_mm=period, duty=duty, roll=roll),
                    optic("lens", 3, f_mm=f, diameter_mm=3.),
                    optic("camera", 3+f, width_mm=4.)])
                xx, yy = np.meshgrid(x, x)
                direction = np.array([np.cos(np.deg2rad(roll)), np.sin(np.deg2rad(roll))])
                spacing = f*wavelength/period
                def order(m):
                    center = m*spacing*direction
                    region = np.hypot(xx-center[0], yy-center[1]) < .18
                    weights = out.intensity[region]
                    centroid = [np.average(z[region], weights=weights) for z in (xx, yy)]
                    return np.array(centroid), weights.sum()

                zero = order(0)[1]
                for m in (-1, 1):
                    centroid, flux = order(m)
                    np.testing.assert_allclose(centroid, m*spacing*direction, atol=.016)
                    self.assertAlmostEqual(flux/zero, np.sinc(duty)**2, delta=.05)
                second = order(2)[1]/zero
                if duty == .5:
                    self.assertLess(second, .008)
                else:
                    self.assertAlmostEqual(second, np.sinc(2*duty)**2, delta=.11)

    def test_zone_plate_focus_moves_with_illumination_wavelength(self):
        # A fixed ring pattern has first-order focal length proportional to 1/lambda.
        design_nm, f = 532., 120.
        plate = optic("zone_plate", 0, diameter_mm=2., design_f_mm=f,
                      design_wavelength_nm=design_nm)
        def spot_flux(wavelength, z):
            out, x = detector([optic("source", -5, waist_mm=.9, wavelength_nm=wavelength),
                               plate, optic("camera", z, width_mm=2.)])
            core = x[None, :]**2 + x[:, None]**2 < .05**2
            return out.intensity[core].sum() * (x[1]-x[0])**2

        red_nm = 665.
        red_focus = f*design_nm/red_nm
        self.assertGreater(spot_flux(design_nm, f), 2.8*spot_flux(design_nm, red_focus))
        self.assertGreater(spot_flux(red_nm, red_focus), 2.8*spot_flux(red_nm, f))

    def test_unresolved_grating_and_zone_plate_report_sampling_limits(self):
        source = optic("source", -5, waist_mm=5.)
        screen = optic("camera", 40, width_mm=12.)
        for mask, label in (
            (optic("grating", 0, period_mm=.04), "光栅"),
            (optic("zone_plate", 0, diameter_mm=4., design_f_mm=30.), "波带"),
        ):
            with self.subTest(mask=mask.kind):
                out = trace(Scene((source, mask, screen)))
                self.assertIsNone(out.intensity)
                self.assertIn(label, out.message)
                self.assertIn("采样", out.message)

    def test_disk_poisson_spot_and_complementary_aperture(self):
        # On axis behind a Gaussian-illuminated disk E_stop/E_free is
        # exp(-R²/w² + i*pi*R²/(lambda*z)) for a waist at the mask plane.
        radius, waist, wavelength = .36, .75, .000532
        z = radius**2/(3*wavelength)  # phase difference is 3*pi
        source = optic("source", -.1, waist_mm=waist)
        screen = optic("camera", z, width_mm=2.)
        def picture(mask):
            return detector([source, mask, screen])
        def center(image):
            n = len(image)//2
            return image[n-1:n+1, n-1:n+1].mean()
        clear, _ = picture(optic("aperture", 0, diameter_mm=5.))
        disk, x = picture(optic("disk_stop", 0, diameter_mm=5., stop_diameter_mm=2*radius))
        hole, _ = picture(optic("aperture", 0, diameter_mm=2*radius))
        amplitude = np.exp(-(radius/waist)**2)
        self.assertAlmostEqual(center(disk.intensity)/center(clear.intensity),
                               amplitude**2, delta=.09)
        self.assertAlmostEqual(center(hole.intensity)/center(clear.intensity),
                               (1+amplitude)**2, delta=.18)
        # First dark ring bounds the axial bright spot within the geometric shadow.
        radial = np.hypot(x[:, None], x[None, :])
        dark_ring = (radial>.04) & (radial<.05)
        self.assertLess(disk.intensity[dark_ring].mean(), .15*center(disk.intensity))

    def test_flat_glass_air_glass_reflected_power(self):
        source = optic("source", -5, wavelength_nm=532., waist_mm=.8)
        camera = optic("camera", .2, width_mm=3.)
        clear, _ = detector([source, optic("aperture", 0, diameter_mm=4.), camera])
        for index in (1.5, 1.8):
            for gap_um in (0., .133, .266):
                with self.subTest(index=index, gap_um=gap_um):
                    gap = optic("air_gap", 0, diameter_mm=4., gap_um=gap_um, wedge_mrad=0.,
                                radius_mm=0., glass_n=index)
                    reflected, _ = detector([source, gap, camera])
                    expected = ((index**2-1)/(index**2+1))**2 if gap_um == .133 else 0.
                    self.assertAlmostEqual(reflected.power/clear.power, expected, delta=2e-6)

    def test_newton_dark_ring_radii_at_two_wavelengths(self):
        radius = 500.
        gap = optic("air_gap", 0, diameter_mm=4., gap_um=0., wedge_mrad=0.,
                    radius_mm=radius, glass_n=1.5)
        for wave_nm in (480., 632.):
            with self.subTest(wave_nm=wave_nm):
                image, x = detector([optic("source", -5, waist_mm=1.25, wavelength_nm=wave_nm),
                                     gap, optic("camera", .2, width_mm=2.8)])
                center = len(x)//2
                for profile in (image.intensity[center], image.intensity[:, center]):
                    self.assertLess(profile[center], 1e-3*profile.max())
                    for order in (1, 2, 3):
                        # Dark reflected rings obey r_m² = m * lambda * R.
                        r_dark = np.sqrt(order*wave_nm*1e-6*radius)
                        window = abs(x-r_dark) < .06
                        measured = x[window][np.argmin(profile[window])]
                        self.assertAlmostEqual(measured, r_dark, delta=.012)
                        self.assertLess(profile[window].min(), .05*profile.max())

    def test_reflected_wedge_dark_fringe_spacing(self):
        source = optic("source", -5, waist_mm=1.3, wavelength_nm=532.)
        camera = optic("camera", .2, width_mm=3.)
        for slope in (.8, 1.4):
            with self.subTest(slope=slope):
                gap = optic("air_gap", 0, diameter_mm=4., gap_um=1.596, wedge_mrad=slope,
                            radius_mm=0., glass_n=1.5)
                image, x = detector([source, gap, camera])
                # The central thickness is six half-waves, so x=0 is a dark fringe.
                expected = .532/(2*slope)
                for y in (0., .35):
                    row = image.intensity[np.argmin(abs(x-y))]
                    troughs = []
                    for order in range(4):
                        where = abs(x-order*expected) < .2*expected
                        troughs.append(x[where][np.argmin(row[where])])
                        self.assertLess(row[where].min(), .05*row.max())
                    np.testing.assert_allclose(np.diff(troughs), expected, atol=.012)
