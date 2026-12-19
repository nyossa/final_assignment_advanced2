# CRANE+ V2 × SmolVLA：言語で指示した色のブロックを、指示した色の置き場へ運ぶ

Physical AI 応用講座２ 最終課題。

Gazebo 上のロボットアーム CRANE+ V2 が、`pick up the blue block and place it on the yellow target` のような英語の指示文と俯瞰カメラ画像を見て、指示どおりのブロックを指示どおりの置き場へ運びます。
動かしているのは学習済みの SmolVLA（Flow Matching）ポリシーです。

- 動画: （YouTube の URL を記入）
- 説明資料: `report/PAI応用2最終課題_アカウント名.pdf`



https://github.com/user-attachments/assets/caa069b0-a43d-49df-b019-079ef079add6


## タスク

| | 内容 |
|---|---|
| ブロック | 赤・青の 5cm 角が 1 つずつ。置き場所 2 か所 (0, -0.1)・(0.1, -0.1) に、エピソードごとに入れ替えて置く |
| 置き場 | 緑 (0, 0.1)・黄 (0.1, 0.1)。位置は固定 |
| 指示文 | `pick up the {red / blue} block and place it on the {green / yellow} target`（4 種類） |
| 入力 | 指示文、俯瞰カメラ画像（256x256）、関節角（5 次元） |
| 出力 | 関節角の指令 10 step 分（1 秒分。joint1〜4 + グリッパ） |

ブロックの並びを入れ替えるので、「赤」がどちらにあるかは画像を見ないと分かりません。指示文（言語）と画像（視覚）の両方を使わないと解けないタスクにしています。

応用講座１の最終課題（固定位置のブロック 1 つを決まった置き場へ運ぶ）を、次の 3 点で発展させました。
1. 言語で運ぶ物と置き場を指定する（1 タスク → 4 種類の指示 × 2 通りの並び = 8 条件）
2. デモ軌道を、手で合わせた関節角ではなく、同次変換と逆運動学で自動生成する
3. 指示文を rosbag に一緒に記録し、エピソードごとのタスク文として LeRobotDataset に入れる

## 応用講座で学んだことの使いどころ

| 講義 | 使ったところ |
|---|---|
| 応用２ 第2回 空間記述と変換 | world 座標の物体の位置を、同次変換行列でロボット台座の座標に直す（`demo.py` の `world_to_base`） |
| 応用２ 第3回 運動学 | 手首の位置から関節角を余弦定理で解く逆運動学（`demo.py` の `inverse_kinematics`）。8 条件のデモ軌道を自動で作る。URDF の関節の可動範囲内に収まることも確認した |
| 応用２ 第5回 制御 | 関節角の軌道を ros2_control の joint_trajectory_controller（位置制御）に送る。推論した chunk は 1 本の軌道として送り、実行し終わってから次を推論する |
| 応用１ 第3回 データ収集 | rosbag の受信時刻で 10fps に区切り、各トピックの直前の値を使って時刻をそろえる（`rosbag2lerobot.py`） |
| 応用１ 第4・5回 ROS2・模倣学習 | ROS2 パッケージ、`ros2 bag record`、LeRobotDataset、VLA の学習と推論 |
| 応用１ 第6回 オープンソース | 公式 `crane_plus`（Apache-2.0）は編集せず、launch・world を自作パッケージ側で複製して変える |

## システム構成

```
[デモ収集]  demo.py（同次変換＋逆運動学で軌道を生成）──関節指令・指示文──▶ Gazebo（CRANE+ V2）
                                                         └─ ros2 bag record（関節角・指令・画像・/task）
[変換]      rosbag ──rosbag2lerobot.py──▶ LeRobotDataset（32 エピソード、task = 指示文）
[学習]      Colab T4・25 分: SmolVLM2-500M（凍結）＋ Flow Matching の action head（学習）
[推論]      infer.py: 画像＋関節角＋指示文 → SmolVLA → 関節指令 10 step ──▶ Gazebo
```

- ロボット・シミュレータ: CRANE+ V2（[rt-net/crane_plus](https://github.com/rt-net/crane_plus)）、ROS2 Humble、Gazebo（Ignition Fortress）、RViz
- ポリシー: SmolVLA 構成（SmolVLM2-500M を凍結 ＋ 4 層 Transformer の Flow Matching の action head）。講義ノートブックの実装をもとに `model.py` に切り出した
- 環境: Docker（`airobotbook/ros2-desktop-ai-robot-book-humble`）＋ pixi。Mac には何も入れず、すべてコンテナ内で実行する

## ディレクトリ構成

```
config/sim.yaml                 # 色・位置・関節名・トピック・逆運動学の寸法・デモの秒数（設定は 1 か所に集約）
ros2_ws/src/crane_pp/
  launch/sim.launch.py          # Gazebo + RViz + カメラ画像のブリッジ
  worlds/pick_place.sdf         # テーブル・赤/青ブロック・緑/黄の置き場・俯瞰カメラ
  crane_pp/demo.py              # デモ軌道の生成と publish（同次変換・逆運動学）
  crane_pp/infer.py             # 学習済みポリシーで推論して関節指令を publish
scripts/rosbag2lerobot.py       # rosbag → LeRobotDataset
scripts/make_video.py           # 提出動画の作成（推論待ちの静止区間を 2 秒に短縮、2 倍速）
model.py                        # SmolVLA（Flow Matching）
notebooks/train.ipynb           # Colab（T4）で学習
pixi.toml                       # Python 環境と実行コマンド（task）
```

## 実行方法

動作環境: Apple Silicon の Mac ＋ Docker Desktop（学習だけ Google Colab の T4 GPU）。

### 1. コンテナの準備
```bash
# プロジェクト直下で。画面はブラウザで http://localhost:6080/vnc.html（パスワード: ubuntu）
docker run -d --name crane --platform linux/amd64 -p 6080:80 --shm-size=512m \
  -v "$PWD":/home/ubuntu/work airobotbook/ros2-desktop-ai-robot-book-humble:latest
docker exec -u ubuntu crane bash -c 'curl -fsSL https://pixi.sh/install.sh | bash'
```
以下の `pixi run <task>` は、Mac のターミナルから次の形で実行します（`sim` だけは画面を出すので noVNC のターミナルで `cd ~/work && pixi run sim`）。
```bash
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run <task>
```

### 2. シミュレーションとデモ収集
| task | 内容 |
|---|---|
| `build` | 自作パッケージ crane_pp をビルド |
| `sim` | Gazebo + RViz を起動 |
| `demo --episode N` | デモを 1 回流す（N で 8 条件のどれかになる。記録しない） |
| `record` | デモ 32 回（8 条件 × 4）を `data/raw/` に記録（約 20 分） |

### 3. 変換と学習
| task | 内容 |
|---|---|
| `convert` | `data/raw/` → `data/interim/crane_lang`（LeRobotDataset） |
| `zip-dataset` | Colab 用に `crane_lang_dataset.zip` を作る |

Colab で `notebooks/train.ipynb` を開き、ランタイムを T4 GPU にして上から実行します（zip と `model.py` をアップロード、学習は最大 25 分）。ダウンロードされた `smolvla_ckpt.pt` を `checkpoints/` に置きます。

### 4. 推論と動画
```bash
# pixi run sim を起動した状態で。指示文（--block / --target）とブロックの並び（--layout 0 / 1）を選ぶ
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run infer --block blue --target green --layout 0
# 止めるとき
docker exec crane pkill -f infer.py
```
画面収録 2 本を `video/raw1.mov`・`video/raw2.mov` に置き、`pixi run video` で 2 倍速の `video/lang_pick_place_2x.mp4` にします。

## 結果

（推論の結果を記入）

## 注意
- 推論はコンテナの CPU（amd64 エミュレーション）で行うため 1 回 約 10 秒かかり、その間アームは止まります。動画は倍速にしています。
- データセット・チェックポイント・動画はリポジトリに含めていません（`.gitignore`）。
