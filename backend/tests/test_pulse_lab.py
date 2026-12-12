"""Physical limits of the two-probe wave and pulse experiments."""

import unittest

import numpy as np

from src.experiments.pulse_lab import EXPERIMENTS, pulse_snapshot


MODELS = {model.key: model for model in EXPERIMENTS}
C = 0.299792458  # µm/fs


def solve(key, **knobs):
    experiment = MODELS[key]
    return experiment.solve(experiment.defaults() | knobs)


def width_from_moments(time, intensity):
    mean = np.average(time, weights=intensity)
    variance = np.average((time - mean) ** 2, weights=intensity)
    return np.sqrt(8 * np.log(2) * variance)


class PulseLabChecks(unittest.TestCase):
    def test_two_optical_frequencies_and_detector(self):
        changes = dict(probe_a=2, probe_b=10, n_phase=1.43, n_group=1.72, delta=20)
        for view in (1, 2):
            trace = solve("beats", view=view, **changes).trace
            for (_, signal), z in zip(trace.curves, (2, 10)):
                carrier = 2 * np.pi * 0.4 * (1.43 * z / C - trace.x)
                difference = np.pi * 0.02 * (1.72 * z / C - trace.x)
                expected = (
                    (np.cos(carrier + difference) + np.cos(carrier - difference)) / 2
                    if view == 1 else np.cos(difference) ** 2
                )
                np.testing.assert_allclose(signal, expected, atol=1e-13)

    def test_gaussian_bandwidth_and_group_delay(self):
        trace = solve("beats", mode=1, view=2, delta=30, n_group=1.8).trace
        ia, ib = [curve for _, curve in trace.curves]
        self.assertAlmostEqual(
            trace.x[np.argmax(ib)] - trace.x[np.argmax(ia)], 10 * 1.8 / C, delta=0.2
        )
        self.assertAlmostEqual(
            width_from_moments(trace.x, ia), 2 * np.log(2) / (np.pi * 0.030), delta=0.04
        )

    def test_transparent_slab_measured_arrival_and_width(self):
        result = solve("pulse")
        time = result.trace.x
        ia, ib = [intensity for _, intensity in result.trace.curves]
        self.assertAlmostEqual(time[np.argmax(ib)] - time[np.argmax(ia)], 10 * 1.5 / C, delta=0.3)
        self.assertIn("50.0 fs", result.readings[0][1])
        for intensity in (ia, ib):
            self.assertAlmostEqual(width_from_moments(time, intensity), 16, delta=0.02)
        reverse = solve("pulse", probe_a=100, probe_b=0)
        self.assertIn("−50.0", reverse.readings[0][1].replace("-", "−"))
        self.assertAlmostEqual(ia.sum(), ib.sum(), places=6)

    def test_chirp_compression_and_spectral_energy(self):
        changes = dict(medium=1, gvd=8, length=10, chirp=-80)
        trace = solve("pulse", **changes).trace
        width_a, width_b = [width_from_moments(trace.x, i) for _, i in trace.curves]
        expected = 16 * np.hypot(1, 4 * np.log(2) * 80 / 16**2)
        self.assertAlmostEqual(width_a, expected, delta=0.03)
        self.assertAlmostEqual(width_b, 16, delta=0.03)
        spectrum = solve("pulse", view=1, **changes).trace
        np.testing.assert_allclose(spectrum.curves[0][1], spectrum.curves[1][1], atol=1e-13)
        self.assertAlmostEqual(spectrum.x[np.argmax(spectrum.curves[0][1])], 400, delta=1)

    def test_passive_lorentz_slab_changes_spectrum_and_loses_energy(self):
        r = solve("pulse", medium=2)
        input_signal, output_signal = [i for _, i in r.trace.curves]
        transmission = output_signal.sum() / input_signal.sum()
        self.assertGreater(transmission, 0.01)
        self.assertLess(transmission, 0.95)
        spectrum = solve("pulse", medium=2, view=1).trace
        incident, transmitted = [i for _, i in spectrum.curves]
        np.testing.assert_array_less(transmitted, incident + 1e-12)
        self.assertGreater(np.ptp((transmitted / incident)[incident > 0.1]), 0.05)
        self.assertAlmostEqual(transmitted.sum() / incident.sum(), transmission, delta=0.0002)

    def test_instantaneous_field_and_detector_match_tabletop(self):
        v = MODELS["pulse"].defaults() | dict(time=32, medium=1, chirp=-80, probe_b=60)
        z, field, intensity = pulse_snapshot(v)
        iz = np.argmin(abs(z - 6))
        for view, snapshot in ((0, intensity), (2, field)):
            r = MODELS["pulse"].solve(v | dict(view=view))
            it = np.argmin(abs(r.trace.x - 32))
            np.testing.assert_array_equal(snapshot, r.panels[0].data[it])
            self.assertAlmostEqual(snapshot[iz], r.trace.curves[1][1][it], delta=1e-6)
        self.assertTrue((field**2 <= intensity + 1e-6).all())

    def test_detector_lowers_beat_contrast_and_preserves_period(self):
        r = solve("beats", view=2, delta=25, response=20)
        trace = r.trace
        contrast = np.exp(-(np.pi * 0.025 * 20) ** 2 / (4 * np.log(2)))
        predicted = (1 + contrast * np.cos(2 * np.pi * 0.025 * trace.x)) / 2
        np.testing.assert_allclose(trace.curves[0][1], predicted, atol=1e-12)
        image = r.panels[0]
        times = np.linspace(*image.ylim, image.data.shape[0])
        measured = (1 + contrast * np.cos(2 * np.pi * 0.025 * times)) / 2
        np.testing.assert_allclose(image.data[:, 0], measured, atol=1e-7)
        gaussian = solve("beats", view=2, mode=1, response=20, delta=25).trace
        expected_width = np.hypot(20, 2 * np.log(2) / (np.pi * 0.025))
        self.assertAlmostEqual(width_from_moments(gaussian.x, gaussian.curves[0][1]),
                               expected_width, delta=0.001)

    def test_detector_pulse_width_energy_and_physical_field(self):
        r = solve("pulse", response=12)
        self.assertIn("20.0 / 20.0", r.readings[1][1])  # sqrt(16² + 12²)
        self.assertIn("50.0 fs", r.readings[0][1])
        self.assertIn("100.0%", r.readings[2][1])
        self.assertIn("12 fs", r.scale)
        ti, ia = r.trace.x, r.trace.curves[0][1]
        np.testing.assert_allclose(ia, .8 * np.exp(-4 * np.log(2) * (ti / 20) ** 2), atol=2e-8)
        np.testing.assert_allclose(ia, r.panels[0].data[:, 0], atol=1e-7)
        np.testing.assert_allclose(r.trace.curves[1][1], r.panels[0].data[:, -1], atol=1e-7)
        for view in (1, 2):
            raw = solve("pulse", view=view).trace
            observed = solve("pulse", view=view, response=12).trace
            np.testing.assert_array_equal(raw.curves[1][1], observed.curves[1][1])
        v = MODELS["pulse"].defaults()
        for raw, observed in zip(pulse_snapshot(v), pulse_snapshot(v | dict(response=12))):
            np.testing.assert_array_equal(raw, observed)


if __name__ == "__main__":
    unittest.main()
