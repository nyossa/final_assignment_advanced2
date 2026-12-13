---
paths:
  - "ros2_ws/**"
  - "scripts/**"
---

# ROS2（Docker コンテナ）側のルール

- ROS2 Humble。Gazebo は Ignition Gazebo Fortress(`ros_gz` / `ign_ros2_control`)。Gazebo Classic(`gazebo_ros`)の API を使わない。
- 自作ノードは Python(rclpy)で書く。公式 `crane_plus` パッケージは編集せず、自作パッケージ側で launch・world を複製して変更する。
- 関節名・トピック名・コントローラ名は推測せず、`crane_plus_description` / `crane_plus_control` の定義(または `ros2 topic list`)で確認してから使う。
- シム条件(ブロック初期位置・物理シード・照明・カメラ姿勢)はハードコードを散らさず、1か所(設定ファイルまたは launch 引数)に集約する。デモ収集と推論 rollout で同じ値を参照させるため。
- rosbag は `data/raw/` に保存する。変換結果は `data/interim/` に出す。
- 実行はすべて `pixi run ...` 経由。
