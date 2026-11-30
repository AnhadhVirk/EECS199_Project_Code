"""Frame conversions. Positions are metres, quaternions are [x,y,z,w]."""
import math
import numpy as np

# ROS world ENU -> AirSim world NED; ROS body FLU -> AirSim body FRD.
C = np.array([[0., 1., 0.], [1., 0., 0.], [0., 0., -1.]])
D = np.diag([1., -1., -1.])
# Optical coordinates (+x right,+y down,+z forward) -> camera mechanical FLU.
OPTICAL_TO_FLU = np.array([[0., 0., 1.], [-1., 0., 0.], [0., -1., 0.]])


def rpy_matrix(rpy):
    r, p, y = rpy
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr],
                     [sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr],
                     [-sp, cp*sr, cp*cr]])


def matrix_rpy(a):
    p = math.atan2(-a[2, 0], math.hypot(a[0, 0], a[1, 0]))
    if abs(math.cos(p)) > 1e-8:
        return [math.atan2(a[2, 1], a[2, 2]), p, math.atan2(a[1, 0], a[0, 0])]
    return [0., p, math.atan2(-a[0, 1], a[1, 1])]


def quat_matrix(q):
    q = np.asarray(q, dtype=float)
    n = np.linalg.norm(q)
    if not np.isfinite(n) or n < 1e-10:
        raise ValueError("Invalid quaternion")
    x, y, z, w = q / n
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])


def matrix_quat(a):
    a = np.asarray(a, dtype=float)
    tr = np.trace(a)
    if tr > 0:
        s = math.sqrt(1.0 + tr) * 2
        q = [(a[2, 1]-a[1, 2])/s, (a[0, 2]-a[2, 0])/s, (a[1, 0]-a[0, 1])/s, s/4]
    else:
        i = int(np.argmax(np.diag(a)))
        j, k = (i+1) % 3, (i+2) % 3
        s = math.sqrt(1.0 + a[i, i] - a[j, j] - a[k, k]) * 2
        q = [0., 0., 0., 0.]
        q[i] = s/4
        q[j] = (a[j, i]+a[i, j])/s
        q[k] = (a[k, i]+a[i, k])/s
        q[3] = (a[k, j]-a[j, k])/s
    return (np.asarray(q)/np.linalg.norm(q)).tolist()


def body_pose_to_airsim(position, quaternion, rig):
    p = C @ (np.asarray(position) - rig['gazebo_origin_enu_m']) + rig['airsim_origin_ned_m']
    rotation = C @ quat_matrix(quaternion) @ D
    return p.tolist(), matrix_quat(rotation)


def camera_relative_to_airsim(camera):
    p = D @ np.asarray(camera['xyz_flu_m'])
    rotation = D @ rpy_matrix(camera['rpy_flu_rad']) @ D
    return p.tolist(), matrix_quat(rotation)


def intrinsics(width, height, horizontal_fov_deg):
    f = width / (2. * math.tan(math.radians(horizontal_fov_deg)/2.))
    return f, f, (width-1)/2., (height-1)/2.


def box_inertia(mass, size):
    x, y, z = size
    return np.diag([mass*(y*y+z*z)/12., mass*(x*x+z*z)/12., mass*(x*x+y*y)/12.])


def compound_inertia(masses, centres, sizes):
    masses, centres = np.asarray(masses), np.asarray(centres)
    com = np.average(centres, axis=0, weights=masses)
    inertia = np.zeros((3, 3))
    for m, c, size in zip(masses, centres, sizes):
        d = c-com
        inertia += box_inertia(m, size) + m*(np.dot(d, d)*np.eye(3)-np.outer(d, d))
    return com, inertia
