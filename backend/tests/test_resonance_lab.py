import unittest

import numpy as np

from src.experiments.resonance_lab import (
    EXPERIMENTS, RECT_MODES, TURN_ON_PS, decay_energy, decay_parameters,
    dual_state, rect_field, rect_frequencies, ring_response,
)


EXPERIMENT = {experiment.key: experiment for experiment in EXPERIMENTS}


class ResonanceLabTests(unittest.TestCase):
    def test_ring_critical_coupling_and_lossless_download(self):
        v = EXPERIMENT["ring"].defaults()
        critical = ring_response(v, 0.)
        self.assertAlmostEqual(critical["direct"], .9)
        self.assertAlmostEqual(critical["leak"], -.9)
        self.assertAlmostEqual(critical["absorbed"], 1.)
        self.assertAlmostEqual(critical["through"], 0.)
        self.assertAlmostEqual(critical["drop"], 0.)
        ideal = ring_response(v | {"bus": 1, "loss": 1.}, 0.)
        self.assertAlmostEqual(ideal["drop"], 1.)
        self.assertAlmostEqual(ideal["through"], 0.)
        self.assertAlmostEqual(ideal["absorbed"], 0.)

    def test_loss_budget_and_phase_period_over_multiple_ring_resonances(self):
        v = EXPERIMENT["ring"].defaults()
        detuning = np.linspace(-845.25, 975.5, 201)
        for bus, loss, k1, k2 in ((0, .75, .5, .02), (1, .83, .08, .3), (1, 1., .02, .5)):
            settings = v | {"bus": bus, "K": k1, "K2": k2, "loss": loss}
            values = ring_response(settings, detuning)
            np.testing.assert_allclose(values["through"] + values["drop"] + values["absorbed"], 1.,
                                       atol=3.e-14)
            periodic = ring_response(settings, detuning + values["fsr"])
            np.testing.assert_allclose(periodic["amplitude"], values["amplitude"], atol=1.e-12)
        reduced = ring_response(v | {"bus": 1, "K2": 0.}, detuning)
        np.testing.assert_allclose(reduced["through"], ring_response(v, detuning)["through"])

    def test_rectangular_boundary_conditions_nodes_and_degeneracy(self):
        v = EXPERIMENT["rect_cavity"].defaults()
        freqs = rect_frequencies(v)
        np.testing.assert_allclose(freqs[1:4], 299792458. * 1.e-6 * np.sqrt(6) / 4)
        stretched = rect_frequencies(v | {"Lx": 2.4})
        self.assertLess(stretched[1], stretched[2])
        self.assertAlmostEqual(stretched[2], stretched[3])
        for mode in range(len(RECT_MODES)):
            settings = v | {"mode": mode}
            # Ez is tangential on side walls and has zero normal derivative on the end caps.
            for x, y in ((0., .32), (v["Lx"], .59), (.41, 0.), (.21, v["Ly"])):
                self.assertAlmostEqual(rect_field(settings, x, y, .36), 0.)
            dz = .001
            for z in (0., v["Lz"]):
                self.assertAlmostEqual(rect_field(settings, .41, .72, z - dz),
                                       rect_field(settings, .41, .72, z + dz))
        self.assertAlmostEqual(rect_field(v, 1., .4, .22), 0.)
        self.assertAlmostEqual(rect_field(v, .5, 1., 0), 1.)
        self.assertAlmostEqual(rect_field(v, 1.5, 1., 0), -1.)
        for plane, cut in ((0, 50), (2, 50)):
            result = EXPERIMENT["rect_cavity"].solve(v | {"plane": plane, "slice": cut})
            np.testing.assert_allclose(result.panels[0].data, 0., atol=2.e-15)
        spectrum = EXPERIMENT["rect_cavity"].solve(v).trace
        shown = spectrum.x[spectrum.curves[0][1] == 1]
        np.testing.assert_allclose(shown, np.unique(freqs))

    def test_recover_same_loaded_q_from_two_independent_plotted_measurements(self):
        experiment = EXPERIMENT["cavity_decay"]
        v = experiment.defaults()
        for ratio in (1., .1, 5.):
            v["coupling"] = ratio
            scan = experiment.solve(v).trace
            positives = scan.x >= 0
            half = np.interp(.5, scan.curves[0][1][positives][::-1], scan.x[positives][::-1])
            decay = experiment.solve(v | {"mode": 1}).trace
            tail = decay.x >= 0
            lifetime = np.interp(1 / np.e, decay.curves[0][1][tail][::-1], decay.x[tail][::-1])
            expected_q = 200000. / (1 + ratio)
            optical_ghz = 299792458. / 1550.
            self.assertAlmostEqual(optical_ghz / (2 * half) / expected_q, 1., delta=.0001)
            self.assertAlmostEqual(2 * np.pi * optical_ghz * lifetime * .001 / expected_q, 1., delta=.0003)
        _, _, width, tau = decay_parameters(experiment.defaults())
        self.assertAlmostEqual(width, 1.934145, places=5)
        self.assertAlmostEqual(tau, 82.28698, places=4)
        energy = decay_energy(np.array([TURN_ON_PS - 1, TURN_ON_PS, -300, 0, tau, 2 * tau]), tau)
        self.assertEqual(energy[0], 0.)
        self.assertEqual(energy[1], 0.)
        self.assertGreater(energy[2], 0.)
        self.assertLess(energy[2], 1.)
        np.testing.assert_allclose(energy[3:], [1., 1 / np.e, 1 / np.e**2])
        self.assertFalse(any("理论" in name for name, _ in experiment.solve(v).readings))
        self.assertIn("理论加载 Q", dict(experiment.solve(v | {"reveal": 1}).readings))

    def test_two_cavity_eigenvalues_and_time_evolution_share_the_same_hamiltonian(self):
        v = EXPERIMENT["dual_cavity"].defaults()
        for g, delta in ((0., 0.), (0., -19.6), (5., 0.), (8.7, 12.1)):
            settings = v | {"g": g, "delta": delta}
            matrix = np.array([[delta / 2, g], [g, -delta / 2]])
            eigenvalues, vectors = np.linalg.eigh(matrix)
            roots = EXPERIMENT["dual_cavity"].solve(settings).trace
            observed = [np.interp(delta, roots.x, curve) for _, curve in roots.curves]
            np.testing.assert_allclose(observed, eigenvalues[::-1], atol=1.e-10)
            times = np.array([0., 17.9, 50., 224.3])
            expected = vectors @ (np.exp(-2j * np.pi * eigenvalues[:, None] * times * .001)
                                  * vectors[0, :, None])
            amplitudes = np.array(dual_state(settings, times))
            np.testing.assert_allclose(amplitudes, expected, atol=2.e-14)
            np.testing.assert_allclose(np.sum(abs(amplitudes)**2, axis=0), 1.)
        self.assertAlmostEqual(abs(dual_state(v, 50.)[1])**2, 1.)
        self.assertAlmostEqual(abs(dual_state(v, 100.)[1])**2, 0.)


if __name__ == "__main__":
    unittest.main()
