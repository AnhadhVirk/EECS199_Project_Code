import json
import math
import sys
import unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'clover_vla_sim/scripts'))
from rig_math import (C, D, OPTICAL_TO_FLU, rpy_matrix, matrix_rpy, quat_matrix,
                      matrix_quat, body_pose_to_airsim, camera_relative_to_airsim, compound_inertia)


class Frames(unittest.TestCase):
    def setUp(self):
        self.rig = json.loads((ROOT/'clover_vla_sim/config/rig.json').read_text())

    def test_axis_mapping_and_body_forward(self):
        p, q = body_pose_to_airsim([1, 2, 3], [0, 0, 0, 1], self.rig)
        np.testing.assert_allclose(p, [2, 1, -3])
        # A level drone along ENU +X must point NED +Y, not NED +X.
        np.testing.assert_allclose(quat_matrix(q) @ [1, 0, 0], [0, 1, 0], atol=1e-12)

    def test_yaw_north_and_right_handedness(self):
        _, q = body_pose_to_airsim([0, 0, 0], matrix_quat(rpy_matrix([0, 0, math.pi/2])), self.rig)
        np.testing.assert_allclose(quat_matrix(q), np.eye(3), atol=1e-12)
        self.assertAlmostEqual(np.linalg.det(C), 1)
        self.assertAlmostEqual(np.linalg.det(D), 1)

    def test_full_orientation_and_origin(self):
        self.rig['gazebo_origin_enu_m'] = [3, 4, 5]
        self.rig['airsim_origin_ned_m'] = [6, 7, 8]
        p, q = body_pose_to_airsim([3, 4, 5], matrix_quat(rpy_matrix([.2, -.4, .7])), self.rig)
        np.testing.assert_allclose(p, [6, 7, 8])
        np.testing.assert_allclose(quat_matrix(q), C @ rpy_matrix([.2, -.4, .7]) @ D, atol=1e-12)

    def test_down_camera_and_optical_frame(self):
        _, q = camera_relative_to_airsim(self.rig['down'])
        np.testing.assert_allclose(quat_matrix(q) @ [1, 0, 0], [0, 0, 1], atol=1e-12)
        np.testing.assert_allclose(OPTICAL_TO_FLU @ [0, 0, 1], [1, 0, 0])
        optical = rpy_matrix(self.rig['down']['rpy_flu_rad']) @ OPTICAL_TO_FLU
        np.testing.assert_allclose(optical @ [0, 0, 1], [0, 0, -1], atol=1e-12)

    def test_rotation_roundtrips(self):
        rng = np.random.default_rng(6)
        cases = list(rng.uniform(-math.pi, math.pi, (200, 3)))
        cases += [[math.pi, 0, 0], [0, math.pi/2, 0], [0, -math.pi/2, 0], [0, 0, math.pi]]
        for rpy in cases:
            rotation = rpy_matrix(rpy)
            np.testing.assert_allclose(quat_matrix(matrix_quat(rotation)), rotation, atol=1e-12)
            np.testing.assert_allclose(rpy_matrix(matrix_rpy(rotation)), rotation, atol=1e-12)

    def test_bracket_inertia(self):
        com, inertia = compound_inertia([.008, .004], [[.025,0,.0015],[.0485,0,.018]], [[.05,.04,.003],[.003,.04,.03]])
        eigenvalues = np.linalg.eigvalsh(inertia)
        self.assertTrue((eigenvalues > 0).all())
        self.assertLessEqual(eigenvalues[-1], eigenvalues[0]+eigenvalues[1])
        self.assertTrue((com >= [0,0,0]).all())


if __name__ == '__main__':
    unittest.main()
