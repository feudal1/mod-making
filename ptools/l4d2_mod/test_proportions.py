"""Run with python -m unittest ptools.l4d2_mod.test_proportions."""
import tempfile
import unittest
from pathlib import Path

from ptools.l4d2_mod.proportions import patch_proportion_qc


class ProportionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.native = 'version 1\nnodes\n0 "root" -1\n1 "joint" 0\nend\nskeleton\ntime 0\n0 0 0 0 0 0 0\n1 1 0 0 0 0 0\nend\n'
        self.custom = self.native.replace('1 1 0 0 0 0 0', '1 2 0 0 0 0 0')
        (self.folder / 'si_native_reference.smd').write_text(self.native)
        (self.folder / 'si_proportions.smd').write_text(self.custom)
        physics = self.native + 'triangles\nmat\n1 1 0 0 0 0 1 0 0\n1 1 1 0 0 0 1 0 0\n1 1 0 1 0 0 1 0 0\nend\n'
        (self.folder / 'survivor_producer_physics.smd').write_text(physics)

    def test_joint_offsets_and_rigid_physics(self):
        lines = ['$definebone "joint" "root" 1 0 0 0 0 0 0 0 0 0 0 0']
        out = patch_proportion_qc(lines, self.folder)
        self.assertIn('2.000000000 0.000000000 0.000000000', out[0])
        self.assertTrue(any('delta autoplay' in line for line in out))
        self.assertFalse(any('predelta' in line for line in out))
        self.assertTrue(any('subtract "si_native_reference" 0' in line for line in out))
        physics = (self.folder / 'si_physics.smd').read_text().split('triangles\n')[1]
        self.assertEqual(physics.count('\n'), 5)
        self.assertIn('1 2.000000000 1.000000000 0.000000000', physics)

    def test_rotation_delta_is_rejected(self):
        (self.folder / 'si_proportions.smd').write_text(self.custom.replace('1 2 0 0 0 0 0', '1 2 0 0 0 0 1'))
        with self.assertRaisesRegex(ValueError, 'position-only'):
            patch_proportion_qc([], self.folder)

    def test_grip_bind_rotation_is_separate_from_autoplay_delta(self):
        import math

        bind = self.custom.replace('1 2 0 0 0 0 0', f'1 2 0 0 0 0 {math.pi / 2}')
        (self.folder / 'si_bind.smd').write_text(bind)
        out = patch_proportion_qc(['$definebone "joint" "root" 1 0 0 0 0 0 0 0 0 0 0 0'], self.folder)
        self.assertIn('0.000000000 90.000000000 0.000000000', out[0])
        # The proportion pose retains native angles, while the collider rotates.
        self.assertEqual((self.folder / 'si_proportions.smd').read_text(), self.custom)
        physics = (self.folder / 'si_physics.smd').read_text().split('triangles\n')[1]
        self.assertIn('1 1.000000000 0.000000000 0.000000000', physics)

    def test_empty_physics_is_rejected(self):
        (self.folder / 'survivor_producer_physics.smd').write_text(self.native + 'triangles\nend\n')
        with self.assertRaisesRegex(ValueError, 'empty'):
            patch_proportion_qc([], self.folder)


if __name__ == '__main__':
    unittest.main()
