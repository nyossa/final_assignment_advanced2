# ==============================================================
# デモ軌道を publish するノード（学習データ収集用）
#   エピソード番号から「指示文（どの色のブロックを、どの色の置き場へ）」と「ブロックの並び」を決め、
#   逆運動学で関節角の軌道を作って、physicalai_teleop の teleop_keyboard.py と同じく
#   20Hz でアーム・グリッパへ関節指令を送る。指示文も /task に流して rosbag に一緒に記録する。
#   応用講座2 の内容:
#     - world → ロボット台座 の座標変換を同次変換行列で行う（第2回 空間記述と変換）
#     - 手首の位置から関節角を解析的に解く逆運動学（第3回 運動学）
#   使い方: ros2 run crane_pp demo --episode 3
# ==============================================================
import argparse
import subprocess

import numpy as np
import rclpy
import yaml
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

# コンテナ内のプロジェクトのマウント先（CLAUDE.md の docker run を参照）
CONFIG_PATH = '/home/ubuntu/work/config/sim.yaml'
RATE = 20.0  # 指令の周波数 [Hz]（teleop_keyboard.py と同じ）


# --------------------------------------------------------------
# タスク条件
# --------------------------------------------------------------
def episode_condition(cfg, episode):
    """エピソード番号 → (layout, ブロックの色, 置き場の色).

    8 通り（並び 2 × ブロック 2 × 置き場 2）を順番に回して、各条件のデモ数をそろえる。
    """
    layout = episode % 2
    block = cfg['block_colors'][(episode // 2) % 2]
    target = list(cfg['targets'])[(episode // 4) % 2]
    return layout, block, target


def block_positions(cfg, layout):
    """layout → {ブロックの色: world 座標 [x, y]}. layout 1 では 2 色の置き場所を入れ替える."""
    colors = cfg['block_colors'] if layout == 0 else cfg['block_colors'][::-1]
    return dict(zip(colors, cfg['block_slots']))


def task_text(cfg, block, target):
    """VLM に渡す指示文."""
    return cfg['task_template'].format(block=block, target=target)


# --------------------------------------------------------------
# 座標変換と逆運動学
# --------------------------------------------------------------
def world_to_base(cfg, p_world):
    """world 座標の点を、ロボット台座の座標に変換する（第2回 同次変換行列）.

    T_world_base は「台座から見た座標を world に直す」4x4 行列。台座は回転なしで base_position にある。
    逆行列をかけると world → 台座 になる。
    """
    T_world_base = np.eye(4)
    T_world_base[:3, 3] = cfg['base_position']  # 並進だけ（回転は単位行列）
    p = np.append(p_world, 1.0)  # 同次座標 [x, y, z, 1]
    return (np.linalg.inv(T_world_base) @ p)[:3]


def inverse_kinematics(cfg, x, y, z):
    """手首（joint4）を台座座標 (x, y, z) に置き、手先を真下に向ける関節角 [joint1..joint4] を求める（第3回 逆運動学）.

    joint1 で向きを決めたあと、joint2・joint3 は縦の平面内の 2 リンクアームとして余弦定理で解く。
    joint4 は手先が真下を向くように、3 つの関節の角度の和が 180 度になるようにする。
    角度は真上を 0 とし、前に倒れる向きを正とする（URDF の joint3・joint4 は回転軸が逆向きなので符号を反転して返す）。
    """
    h, l2, l3 = cfg['link_lengths']
    j1 = np.arctan2(y, x)  # 真上から見た向き
    r = np.hypot(x, y)  # 水平距離
    dz = z - h  # joint2 からの高さ
    # 余弦定理: r^2 + dz^2 = l2^2 + l3^2 + 2*l2*l3*cos(q3)（肘を前に曲げる解を使う）
    q3 = np.arccos((r**2 + dz**2 - l2**2 - l3**2) / (2 * l2 * l3))
    q2 = np.arctan2(r, dz) - np.arctan2(l3 * np.sin(q3), l2 + l3 * np.cos(q3))
    q4 = np.pi - q2 - q3  # 手先を真下に向ける
    return np.array([j1, q2, -q3, -q4])


def wrist_target(cfg, p_world, z):
    """物体の world 座標 [x, y] → 手首を置く台座座標 [x, y, z]（掴む点のずれの分だけ手前にする）."""
    p = world_to_base(cfg, [p_world[0], p_world[1], cfg['base_position'][2]])
    r = np.hypot(p[0], p[1])
    scale = (r - cfg['grasp_offset']) / r
    return p[0] * scale, p[1] * scale, z


# --------------------------------------------------------------
# デモ軌道
# --------------------------------------------------------------
def make_waypoints(cfg, layout, block, target):
    """1 エピソードのウェイポイント [(関節角 5 次元, 到達までの秒数), ...] を作る."""
    op, cl = cfg['gripper_open'], cfg['gripper_close']
    d = cfg['durations']
    pick = block_positions(cfg, layout)[block]
    place = cfg['targets'][target]

    def ik(p, z, grip):
        return np.append(inverse_kinematics(cfg, *wrist_target(cfg, p, z)), grip)

    def carry(p, grip):
        # 運ぶ姿勢: joint1 だけ物体の方へ向け、joint2〜4 は sim.yaml の carry_joints
        j1 = np.arctan2(p[1], p[0])
        return np.array([j1, *cfg['carry_joints'], grip])

    home = np.array([0.0, 0.0, 0.0, 0.0, op])
    return [
        (home, d['home']),
        (ik(pick, cfg['hover_z'], op), d['hover']),
        (ik(pick, cfg['grasp_z'], op), d['descend']),
        (ik(pick, cfg['grasp_z'], cl), d['grip']),
        (ik(pick, cfg['hover_z'], cl), d['lift']),
        (carry(pick, cl), d['carry_up']),
        (carry(place, cl), d['rotate']),
        (ik(place, cfg['place_z'], cl), d['place']),
        (ik(place, cfg['place_z'], op), d['release']),
        (ik(place, cfg['hover_z'], op), d['retreat']),
        (home, d['return']),
    ]


def interpolate(waypoints):
    """ウェイポイントを直前の姿勢から線形補間して、20Hz の指令列 (N, 5) にする."""
    commands = []
    prev = waypoints[0][0]
    for q, sec in waypoints:
        n = int(round(sec * RATE))
        for k in range(1, n + 1):
            commands.append(prev + (q - prev) * k / n)
        prev = q
    return np.array(commands)


def reset_blocks(cfg, layout):
    """Gazebo の set_pose サービスで 2 つのブロックを layout の位置に戻す（エピソードの初期条件をそろえる）.

    ブロックはロボットの方へ向ける（yaw = 台座から見た向き）。グリッパが面に平行に当たるようにするため。
    """
    for color, (x, y) in block_positions(cfg, layout).items():
        yaw = np.arctan2(y, x)
        subprocess.run(
            ['ign', 'service', '-s', '/world/default/set_pose',
             '--reqtype', 'ignition.msgs.Pose', '--reptype', 'ignition.msgs.Boolean',
             '--timeout', '3000',
             '--req', f'name: "{color}_block", position: {{x: {x}, y: {y}, z: {cfg["block_z"]}}}, '
                      f'orientation: {{z: {np.sin(yaw / 2)}, w: {np.cos(yaw / 2)}}}'],
            check=True)


def make_command(joint_names, positions):
    """関節名と目標角から、0.1 秒後に到達する 1 点だけの JointTrajectory を作る（teleop_keyboard.py と同じ形）."""
    msg = JointTrajectory()
    msg.joint_names = joint_names
    pt = JointTrajectoryPoint()
    pt.positions = [float(p) for p in positions]
    pt.time_from_start.nanosec = int(0.1 * 1e9)
    msg.points.append(pt)
    return msg


class DemoNode(Node):
    def __init__(self, episode):
        # Gazebo の時刻で動かす（シムが実時間より遅くても軌道の速さが変わらないように）
        super().__init__('crane_pp_demo',
                         parameter_overrides=[Parameter('use_sim_time', value=True)])
        self.cfg = yaml.safe_load(open(CONFIG_PATH))
        self.arm_pub = self.create_publisher(JointTrajectory, self.cfg['arm_topic'], 10)
        self.gripper_pub = self.create_publisher(JointTrajectory, self.cfg['gripper_topic'], 10)
        self.task_pub = self.create_publisher(String, self.cfg['task_topic'], 10)

        # エピソード番号から条件を決め、指令列を作る
        layout, block, target = episode_condition(self.cfg, episode)
        self.task = task_text(self.cfg, block, target)
        self.commands = interpolate(make_waypoints(self.cfg, layout, block, target))
        self.step = 0
        self.done = False

        # エピソード開始前にブロックを並べ直す
        reset_blocks(self.cfg, layout)
        self.timer = self.create_timer(1.0 / RATE, self.publish_command)
        self.get_logger().info(f'episode {episode} (layout {layout}): "{self.task}" '
                               f'{len(self.commands)} commands ({len(self.commands) / RATE:.1f} s)')

    def publish_command(self):
        # 全指令を送り終えたら終了フラグを立てる（main のループが抜ける）
        if self.step >= len(self.commands):
            self.done = True
            return
        cmd = self.commands[self.step]
        self.arm_pub.publish(make_command(self.cfg['arm_joints'], cmd[:4]))
        self.gripper_pub.publish(make_command([self.cfg['gripper_joint']], cmd[4:]))
        self.task_pub.publish(String(data=self.task))  # 指示文も毎回流す（rosbag に確実に残すため）
        self.step += 1


def main():
    parser = argparse.ArgumentParser(description='デモ軌道を 1 エピソード流す')
    parser.add_argument('--episode', type=int, default=0, help='エピソード番号（指示文とブロックの並びを決める）')
    args = parser.parse_args()
    rclpy.init()
    node = DemoNode(args.episode)
    while rclpy.ok() and not node.done:
        rclpy.spin_once(node)
    node.get_logger().info('demo done')
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
