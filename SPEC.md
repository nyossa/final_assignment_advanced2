## タスク
- シミュレーション（Gazebo）上の CRANE+ V2 で、**言語で指示した色のブロックを、指示した色の置き場へ運ぶ**。学習済みポリシーが指示文と俯瞰カメラ画像を見て動く。
    - テーブルの上に赤・青のブロックが 1 つずつ、緑・黄の置き場が 1 つずつある。
    - 指示文の例: `pick up the blue block and place it on the yellow target`（ブロック 2 色 × 置き場 2 色 = 4 種類）。
    - ブロックの置き場所は 2 か所で、赤と青をエピソードごとに入れ替える（画像を見ないと、どちらを掴めばよいか分からないようにするため）。置き場の位置は固定。
- 応用講座１の最終課題（固定位置のブロック 1 つを決まった置き場へ運ぶ）を発展させたもの。
- 動画: 指示文を変えた 2 回の推論を Gazebo＋RViz で撮り、つなげて 1〜3 分の動画にする。

## 提出物（最終課題ガイドライン 12/10 版）
- 動画（1〜3 分。倍速可、倍速なら動画内か概要欄に明記）。YouTube に限定公開以上で、タイトル `PAI最終課題_アカウント名`。
- GitHub の公開リポジトリ（README に実行方法）。
- 説明資料（PDF）: `PAI応用2最終課題_アカウント名.pdf`。概要・目的・工夫した点など。
- 提出物に氏名・所属・メールアドレスを書かない。
- 締め切り: 2027-01-07 17:00。

## 応用講座で学んだことの使いどころ
- 応用２ 第2回（空間記述と変換）: world 座標のブロック・置き場の位置を、同次変換行列でロボット台座の座標に直す（demo.py）。
- 応用２ 第3回（運動学）: 手首の位置から関節角を解析的に解く逆運動学で、8 条件のデモ軌道を自動で作る（demo.py）。手で関節角を合わせていた応用１から置き換える。
- 応用２ 第5回（制御）: 関節角の指令は ros2_control の joint_trajectory_controller（位置制御）に軌道として送る。
- 応用１ 第3回（データ収集）: rosbag の受信時刻で 10fps に区切り、直前値保持で各トピックの時刻をそろえる。
- 応用１ 第4・5回（ROS2・模倣学習）: ROS2 パッケージ、rosbag 記録、LeRobotDataset、SmolVLA（Flow Matching）の学習と推論。
- 応用１ 第6回（オープンソース）: 公式 crane_plus パッケージ（Apache-2.0）は編集せず、自作パッケージ側で複製して変える。

## 注意点
- ポリシーの学習は Google Colab 無料枠の T4 GPU で動く ipynb にする。学習は最大でも 30 分程度（長時間の学習はぜったい NG）。過学習は問題ない（目的は学習のため）。
- 学習済みポリシー自身が動画内でタスクを成功させる（スクリプト動作での代替は不可）。

## 参考資料
- `../reference/応用講座１/`・`../reference/応用講座２/`: 講義資料（PDF）。
- `reference/basic_final_assignment.ipynb`: SmolVLA＋Flow Matching の実装（8章: モデル、9章: 学習ループ・action 正規化）。LIBERO 関連は使わない。
- `reference/lecture_materials_session4.pdf`: ROS2 パッケージ作成、`crane_plus_gazebo` 起動、rclpy の `/joint_states` 購読・`joint_trajectory` 配信。
- `reference/lecture_materials_session5.pdf`: デモ収集、`ros2 bag record`、rosbag→LeRobotDataset 変換（`rosbag2lerobot.py`）、学習・推論の流れ。

## 使用する技術
- pixi（Python 環境とタスク。コンテナ内で実行）
- ポリシー層: SmolVLA（Flow Matching）＋LeRobot
- ロボット・環境層: CRANE+ V2（RT Corporation 公式 ROS2 パッケージ `rt-net/crane_plus`）＋Gazebo（Ignition Fortress）＋RViz＋rosbag

## 必ず守る注意点
- あとでレビューするため、できる限りシンプルな実装にする。スクリプト数もできる限り少なくする。
- スクリプトや設定ファイルには、何をしているか分かる日本語コメントを残す。
- Flow Matching は basic_final_assignment.ipynb を参考にシンプルに実装する。
- Docker コンテナ `airobotbook/ros2-desktop-ai-robot-book-humble:latest` を使う。
- 実装はできる限り `reference` 配下の資料に近い書き方にする。
- MacBook Pro（Apple Silicon）の CPU のみで動かす。ただし Flow Matching の学習は ipynb で Google Colab の T4 GPU で行う。
