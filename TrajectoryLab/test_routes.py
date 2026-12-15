"""Focused regression tests. Run with python -m unittest from TrajectoryLab."""
from pathlib import Path
import unittest
import torch
from evaluate import score
from motion import X, BASIS, decode, load, scenes, teacher


class Routes(unittest.TestCase):
    def test_segment_not_just_vertices(self):
        # The center is exactly halfway between two sampled vertices. Both vertices
        # clear the radius, but the chord lies 0.01 cm inside the circle.
        center = (X[60] + X[61]) / 2
        geometry = torch.tensor([[center, 0., 65., 1.]])
        y = torch.full_like(X, 99.99)
        self.assertGreater(torch.hypot(X - center, y).min(), 100.)
        self.assertEqual(score(geometry, y[None])['safe'], 0)

    def test_wrong_side_even_if_clear(self):
        geometry = torch.tensor([[400., 0., 65., -1.]])
        stats = score(geometry, torch.full_like(X[None], 200.))
        self.assertEqual(stats['safe'], 1)
        self.assertEqual(stats['success'], 0)

    def test_boundaries_and_support(self):
        self.assertEqual(BASIS.shape, (121, 7))
        self.assertTrue((BASIS[[0, -1]] == 0).all())
        self.assertTrue((BASIS >= 0).all())
        self.assertTrue((BASIS.sum(1) <= 1 + 1e-6).all())
        scene = scenes(500, 1)
        self.assertEqual(score(scene, decode(teacher(scene, 2)))['success'], 500)

    def test_checkpoint(self):
        model = load(Path(__file__).resolve().parent / 'route.pt')
        scene = scenes(32, 42)
        y = decode(model.sample(scene))
        self.assertTrue(torch.isfinite(y).all())
        self.assertTrue(torch.equal(y, decode(model.sample(scene))))
        self.assertFalse(torch.equal(y, decode(model.sample(scene, seed=2027))))
        self.assertEqual(score(scene, y)['success'], 32)
        for k in (0, 101):
            with self.assertRaises(ValueError):
                model.sample(scene, k)


if __name__ == '__main__':
    unittest.main()
