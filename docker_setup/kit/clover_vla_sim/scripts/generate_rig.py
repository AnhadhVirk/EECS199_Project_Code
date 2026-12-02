#!/usr/bin/env python3
"""Regenerate sample URDF payload and AirSim settings from config/rig.json."""
import json
import math
from pathlib import Path
import numpy as np
from rig_math import D, rpy_matrix, matrix_rpy, box_inertia, compound_inertia

ROOT = Path(__file__).resolve().parents[1]


def numbers(v):
    return ' '.join(format(float(x), '.12g') for x in v)


def inertia_xml(mass, centre, inertia):
    return (f'<inertial><origin xyz="{numbers(centre)}"/><mass value="{mass}"/>'
            f'<inertia ixx="{inertia[0,0]:.12g}" iyy="{inertia[1,1]:.12g}" izz="{inertia[2,2]:.12g}" '
            f'ixy="{inertia[0,1]:.12g}" ixz="{inertia[0,2]:.12g}" iyz="{inertia[1,2]:.12g}"/></inertial>')


def box_elements(centre, size):
    return ''.join(f'<{tag}><origin xyz="{numbers(centre)}"/><geometry><box size="{numbers(size)}"/></geometry></{tag}>'
                   for tag in ('visual', 'collision'))


def main():
    rig = json.loads((ROOT/'config/rig.json').read_text())
    rpc_port = int(rig.get('rpc_port', 41451))
    if not 1 <= rpc_port <= 65535:
        raise ValueError('rpc_port must be in 1..65535')
    p = rig['payload']; f = rig['front']
    L, W, H, T = (p[k] for k in ('bracket_length_m', 'bracket_width_m', 'bracket_upright_height_m', 'bracket_thickness_m'))
    assert 0 < T < min(L, W, H) and p['camera_mass_kg'] > 0 and p['bracket_mass_kg'] > 0
    for key in ('front', 'down'):
        assert 1 < rig[key]['horizontal_fov_deg'] < 179
    assert int(rig['width']) > 0 and int(rig['height']) > 0 and rig['render_hz'] > 0
    centres = [[L/2, 0, T/2], [L-T/2, 0, T+H/2]]
    sizes = [[L, W, T], [T, W, H]]  # Non-overlapping solid plates, no mounting holes.
    volumes = np.prod(sizes, axis=1)
    masses = p['bracket_mass_kg'] * volumes / volumes.sum()
    com, inertia = compound_inertia(masses, centres, sizes)
    cam_size = p['camera_box_xyz_m']; cam_com = [-cam_size[0]/2., 0, 0]
    front_relative = np.asarray(f['xyz_flu_m']) - p['bracket_origin_flu_m']
    payload = f'''<?xml version="1.0"?>
<robot name="clover_payload" xmlns:xacro="http://ros.org/wiki/xacro">
  <!-- Generated example. All lengths m, masses kg, inertia kg m^2. -->
  <link name="front_camera_bracket">
    {''.join(box_elements(c, s) for c, s in zip(centres, sizes))}
    {inertia_xml(p['bracket_mass_kg'], com, inertia)}
  </link>
  <joint name="front_camera_bracket_joint" type="fixed">
    <parent link="base_link"/><child link="front_camera_bracket"/>
    <origin xyz="{numbers(p['bracket_origin_flu_m'])}"/>
  </joint>
  <link name="front_camera_link">
    {box_elements(cam_com, cam_size)}
    {inertia_xml(p['camera_mass_kg'], cam_com, box_inertia(p['camera_mass_kg'], cam_size))}
  </link>
  <joint name="front_camera_joint" type="fixed">
    <parent link="front_camera_bracket"/><child link="front_camera_link"/>
    <origin xyz="{numbers(front_relative)}" rpy="{numbers(f['rpy_flu_rad'])}"/>
  </joint>
  <link name="front_camera_optical"/>
  <joint name="front_camera_optical_joint" type="fixed">
    <parent link="front_camera_link"/><child link="front_camera_optical"/>
    <origin xyz="0 0 0" rpy="{-math.pi/2} 0 {-math.pi/2}"/>
  </joint>
  <xacro:if value="$(arg front_gazebo)">
    <gazebo reference="front_camera_link">
      <sensor name="front_camera" type="camera">
        <always_on>true</always_on><update_rate>10</update_rate><visualize>false</visualize>
        <camera><horizontal_fov>{math.radians(f['horizontal_fov_deg'])}</horizontal_fov>
          <image><width>{rig['width']}</width><height>{rig['height']}</height><format>R8G8B8</format></image>
          <clip><near>0.02</near><far>100</far></clip>
        </camera>
        <plugin name="front_camera_ros" filename="libgazebo_ros_camera.so">
          <robotNamespace>/</robotNamespace><cameraName>front_camera</cameraName>
          <imageTopicName>image_raw</imageTopicName><cameraInfoTopicName>camera_info</cameraInfoTopicName>
          <frameName>front_camera_optical</frameName><updateRate>10</updateRate>
        </plugin>
      </sensor>
    </gazebo>
  </xacro:if>
</robot>
'''
    (ROOT/'urdf/payload.xacro').write_text(payload)
    cameras = {}
    for key in ('front', 'down'):
        c = rig[key]; position = D @ np.asarray(c['xyz_flu_m'])
        roll, pitch, yaw = np.degrees(matrix_rpy(D @ rpy_matrix(c['rpy_flu_rad']) @ D))
        cameras[c['airsim_camera']] = dict(zip(('X', 'Y', 'Z'), position.tolist()))
        cameras[c['airsim_camera']].update(Roll=float(roll), Pitch=float(pitch), Yaw=float(yaw),
            CaptureSettings=[{'ImageType': 0, 'Width': rig['width'], 'Height': rig['height'],
                              'FOV_Degrees': c['horizontal_fov_deg'], 'MotionBlurAmount': 0}])
    settings = {'SettingsVersion': 1.2, 'SimMode': 'ComputerVision', 'EnableRpc': True,
                'ApiServerPort': rpc_port, 'LocalHostIp': '127.0.0.1', 'ViewMode': 'NoDisplay',
                'SubWindows': [{'WindowID': i, 'Visible': False} for i in range(3)],
                'Vehicles': {rig['vehicle_name']: {'VehicleType': 'ComputerVision', 'AutoCreate': True,
                                                  'X': 0, 'Y': 0, 'Z': 0, 'Cameras': cameras}}}
    (ROOT/'config/airsim_settings.json').write_text(json.dumps(settings, indent=2)+'\n')
    scad = f'''// EXAMPLE SIMULATION BRACKET. NOT A FIT-VERIFIED PRINT DESIGN.
// Units mm. Local origin matches front_camera_bracket in the URDF.
length={L*1000}; width={W*1000}; height={H*1000}; thickness={T*1000};
union() {{
  translate([0,-width/2,0]) cube([length,width,thickness]);
  translate([length-thickness,-width/2,thickness]) cube([thickness,width,height]);
}}
// Add measured holes, clearances, ribs and inserts before physical use.
'''
    (ROOT.parent/'cad').mkdir(exist_ok=True)
    (ROOT.parent/'cad/example_bracket.scad').write_text(scad)
    print('Generated payload.xacro, airsim_settings.json and example_bracket.scad')


if __name__ == '__main__':
    main()
