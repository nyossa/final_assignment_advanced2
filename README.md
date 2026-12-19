# final_assignment_advanced2
Physical AI応用講座２の最終課題用レポジトリ

Gazebo 上のロボットアーム **CRANE+ V2** に、自作の **SmolVLA（Vision-Language-Action, Flow Matching）** ポリシーで
「**言語で指示した色のブロックを掴んで、指示した色の置き場に置く**」タスクを実行させる。
応用講座１の最終課題（固定位置の赤ブロック 1 つを緑の置き場へ運ぶ）を発展させたもの。

https://github.com/user-attachments/assets/caa069b0-a43d-49df-b019-079ef079add6

- 動作の様子: `video/lang_pick_place_2x.mp4`（2 倍速・2 分 1 秒。推論待ちでアームが止まっている区間は 2 秒に短縮。ポリシーの推論だけで動かしている）
  - 指示 1: `pick up the blue block and place it on the green target`
  - 指示 2: `pick up the red block and place it on the yellow target`

## 目次
- [タスク](#タスク)
- [応用講座１からの発展](#応用講座１からの発展)
- [使用した技術](#使用した技術)
- [応用講座で学んだことの使いどころ](#応用講座で学んだことの使いどころ)
- [システム構成](#システム構成)
- [ディレクトリ構成](#ディレクトリ構成)
- [データの流れ（どのファイルが何を読み、何を作るか）](#データの流れどのファイルが何を読み何を作るか)
- [学習関連](#学習関連)
- [実行方法](#実行方法)
- [pixi のタスク一覧](#pixi-のタスク一覧)
- [結果](#結果)

## タスク
| 項目 | 内容 |
|---|---|
| ロボット | CRANE+ V2（RT Corporation 公式 ROS 2 パッケージ `crane_plus`）、Gazebo（Ignition Fortress）上 |
| ブロック | 赤・青（5cm 角）が 1 つずつ。置き場所 2 か所 (0, −0.1)・(0.1, −0.1) に、エピソードごとに入れ替えて置く（layout 0 / 1） |
| 置き場 | 緑 (0, +0.1)・黄 (0.1, +0.1)。位置は固定 |
| タスク文 | `pick up the {red / blue} block and place it on the {green / yellow} target`（4 種類） |
| 観測 | 俯瞰カメラ画像（256×256）1 枚 + 関節角 5 次元 `[joint1, joint2, joint3, joint4, gripper]` + タスク文 |
| 行動 | 関節角の目標値 5 次元 × 10 ステップ（action chunk。10fps で 1 秒分） |
| 制約 | 学習は Google Colab 無料枠の T4 で 30 分以内、推論は Mac の CPU のみ |

ブロックの並びを入れ替えるので、「赤」がどちらにあるかは画像を見ないと分からない。タスク文（言語）と画像（視覚）の両方を使わないと解けないタスクにしている。

## 応用講座１からの発展
| 項目 | 応用１ | 応用２ |
|---|---|---|
| タスク | 1 種類（赤 → 緑） | 4 種類の指示 × 2 通りの並び = 8 条件 |
| デモ軌道 | 手で合わせた関節角 | 同次変換＋逆運動学で自動生成（`demo.py`） |
| タスク文 | 固定 | `/task` トピックで rosbag に記録し、エピソードごとに LeRobotDataset の `task` に入れる |
| デモ数 | 25 回 | 32 回（8 条件 × 4） |
| 学習 | 1 サンプルずつ動画をデコード（25 分で約 0.4 周） | VLM の出力を事前計算し、action head だけを学習（約 60 周） |

## 使用した技術
| 層 | 技術 |
|---|---|
| ロボット・環境 | ROS 2 Humble、Gazebo（Ignition Fortress）、RViz / MoveIt 2、ros2_control、rosbag2 |
| データ | rosbags（ROS なしで rosbag を読む）、LeRobot v0.6.0 の LeRobotDataset |
| ポリシー | SmolVLA: SmolVLM2-500M（凍結）+ Flow Matching の action head（Transformer 4 層・hidden 256） |
| 学習 | PyTorch、Google Colab（T4 GPU） |
| 実行環境 | Docker（`airobotbook/ros2-desktop-ai-robot-book-humble`）、pixi（Python 環境とタスク）、noVNC |

## 応用講座で学んだことの使いどころ
| 講義 | 使ったところ |
|---|---|
| 応用２ 第2回 空間記述と変換 | world 座標の物体の位置を、同次変換行列でロボット台座の座標に直す（`demo.py` の `world_to_base`） |
| 応用２ 第3回 運動学 | 手首の位置から関節角を余弦定理で解く逆運動学（`demo.py` の `inverse_kinematics`）。8 条件のデモ軌道を自動で作る |
| 応用２ 第5回 制御 | 関節角の軌道を ros2_control の joint_trajectory_controller（位置制御）に送る |
| 応用１ 第3回 データ収集 | rosbag の受信時刻で 10fps に区切り、各トピックの直前の値を使って時刻をそろえる（`rosbag2lerobot.py`） |
| 応用１ 第4・5回 ROS2・模倣学習 | ROS2 パッケージ、`ros2 bag record`、LeRobotDataset、VLA の学習と推論 |
| 応用１ 第6回 オープンソース | 公式 `crane_plus`（Apache-2.0）は編集せず、launch・world を自作パッケージ側で複製して変える |

## システム構成
```
 ① シミュレーション           ② デモ収集                        ③ データ変換
 Gazebo + CRANE+ V2   ──▶   demo.py（同次変換＋逆運動学で  ──▶   rosbag2lerobot.py
 赤/青ブロック・               8 条件の軌道を生成）を 32 回実行     直前値保持で 10fps に同期
 緑/黄の置き場・俯瞰カメラ      ros2 bag record で記録（/task 含む）  → LeRobotDataset（10736 フレーム）
        ▲                                                               │ zip でアップロード
        │ 関節指令（/crane_plus_*_controller/joint_trajectory）           ▼
 ⑤ 推論（コンテナの CPU）                                    ④ 学習（Colab T4, 30 分以内）
 infer.py: 画像・/joint_states・タスク文から  ◀── checkpoint ──  train.ipynb: VLM の出力を事前計算し、
 1 秒分の行動を推論して publish                                 action head を Flow Matching で学習
```

推論の流れ（`infer.py`）:
1. 起動時に、ブロックを指定の並び（`--layout`）に置き直し、アームを初期姿勢にする
2. 最新の俯瞰画像・関節角・タスク文から、SmolVLA で 10 ステップ分の関節角を推論する（Euler 法 10 回。初期ノイズは 0 に固定）
3. 推論結果をデモの関節角の範囲に clip し、1 本の軌道としてアームとグリッパのコントローラに送る
4. 実行し終わった後に撮られた画像・関節角がそろったら 2 に戻る

## ディレクトリ構成
`*` は git 管理外（実行中に作られるもの・大きいもの）。

```
.
├── README.md                       # このファイル（第三者向けの説明）
├── pixi.toml                       # Python 環境（convert / infer）とタスク定義
├── pixi.lock                       # pixi が作る、パッケージの版の記録
├── .gitignore
├── config/
│   └── sim.yaml                    # 色・位置・関節名・トピック・タスク文・逆運動学の寸法・デモの秒数（共通の設定）
├── model.py                        # SmolVLA + Flow Matching のモデル定義（学習と推論で共通）
├── scripts/
│   ├── rosbag2lerobot.py           # rosbag → LeRobotDataset の変換
│   └── make_video.py               # 画面収録 2 本 → 2 倍速の提出動画（pixi run video）
├── notebooks/
│   └── train.ipynb                 # Colab T4 での学習ノートブック
├── ros2_ws/                        # ROS 2 のワークスペース
│   ├── src/crane_pp/               # 自作 ROS 2 パッケージ（ament_python）
│   │   ├── launch/
│   │   │   └── sim.launch.py       # Gazebo + RViz の起動（pixi run sim）
│   │   │                           #   Gazebo: ExecuteProcess で `ign gazebo -r pick_place.sdf` を実行
│   │   │                           #   RViz: include した公式の run_move_group.launch.py の中で MoveIt と一緒に起動
│   │   │                           #   最後の LaunchDescription([...]) に並べたものが同時に起動する
│   │   ├── worlds/
│   │   │   └── pick_place.sdf      # テーブル・赤/青ブロック・緑/黄の置き場・俯瞰カメラ
│   │   ├── crane_pp/
│   │   │   ├── __init__.py
│   │   │   ├── demo.py             # 同次変換＋逆運動学でデモ軌道を作って流し、タスク文を /task に流すノード
│   │   │   └── infer.py            # 学習済みポリシーで動かすノード（--block / --target / --layout）
│   │   ├── resource/crane_pp       # ament のパッケージ登録用（空ファイル）
│   │   ├── package.xml             # パッケージ情報・依存
│   │   ├── setup.py                # インストール内容と ros2 run のコマンド登録
│   │   └── setup.cfg               # スクリプトのインストール先
│   └── build/ install/ log/  *     # pixi run build（colcon build）の出力
├── data/  *
│   ├── raw/ep0〜ep31/              # pixi run record が記録した rosbag（1 エピソード = 1 フォルダ）
│   └── interim/crane_lang/         # pixi run convert が作った LeRobotDataset（data / meta / videos）
├── crane_lang_dataset.zip  *       # pixi run zip-dataset が作る、Colab にアップロードする zip
├── checkpoints/  *
│   └── smolvla_ckpt.pt             # Colab で学習した重み（train.ipynb がダウンロードさせる）
├── video/  *
│   ├── raw1.mov / raw2.mov         # Mac の画面収録（元動画。指示 1・指示 2）
│   └── lang_pick_place_2x.mp4      # 提出動画（pixi run video で作る 2 倍速版）
├── __pycache__/  *                 # model.py を import したときに Python が作るキャッシュ
└── .pixi/  *                       # pixi が作る Python 環境の実体
```

## データの流れ（どのファイルが何を読み、何を作るか）
| 段階 | 実行するもの | 読むもの | 作るもの |
|---|---|---|---|
| ① シミュレーション | `sim.launch.py`（`pixi run sim`） | `pick_place.sdf`、イメージ内の crane_plus | Gazebo・RViz の画面、トピック `/joint_states`・`/image_raw`・`/clock` |
| ② デモ収集 | `demo.py` + `ros2 bag record`（`pixi run record`） | `config/sim.yaml`（位置・寸法・秒数） | `data/raw/ep0〜ep31`（rosbag。1 回のデモ = 1 フォルダ。`/task` を含む） |
| ③ データ変換 | `scripts/rosbag2lerobot.py`（`pixi run convert`） | `data/raw/`、`config/sim.yaml` | `data/interim/crane_lang`（LeRobotDataset）→ zip にして `crane_lang_dataset.zip` |
| ④ 学習 | `notebooks/train.ipynb`（Colab） | `crane_lang_dataset.zip`、`model.py` | `checkpoints/smolvla_ckpt.pt`（学習した重みと正規化の統計量） |
| ⑤ 推論 | `infer.py`（`pixi run infer`） | `smolvla_ckpt.pt`、`model.py`、`config/sim.yaml`、トピック | アーム・グリッパへの関節指令 |
| ⑥ 動画 | `scripts/make_video.py`（`pixi run video`） | `video/raw1.mov`・`raw2.mov`（Mac の画面収録） | `video/lang_pick_place_2x.mp4` |

### 学習関連
#### `ros2_ws/src/crane_pp/crane_pp/demo.py` — デモ軌道の自動生成
1. エピソード番号から条件を決める（layout = ep % 2、ブロック = [赤, 青][(ep // 2) % 2]、置き場 = [緑, 黄][(ep // 4) % 2]）
2. `world_to_base`: ブロック・置き場の world 座標を、同次変換行列でロボット台座の座標に直す
3. `inverse_kinematics`: 手先を真下に向けたときの手首の位置から、関節角を余弦定理で解く
4. 初期姿勢 → ブロックの真上 → 下降 → 掴む → 持ち上げ → 運ぶ姿勢 → 旋回 → 置く → 初期姿勢、を線形補間して 20Hz で指令する（1 回シム時間 22 秒）
5. タスク文を `/task` に流す（rosbag に一緒に記録するため）

#### `scripts/rosbag2lerobot.py` — rosbag → LeRobotDataset の変換
1. `data/raw/` の各 bag（1 bag = 1 エピソード）から、`/joint_states`・アーム指令・グリッパ指令・`/image_raw`・`/task` を読む
2. 4 トピックがそろっている時間を 0.1 秒（10fps）刻みに区切り、各時刻で「その時刻以前の一番新しい値」を使う（直前値保持）
3. 1 フレーム = 画像 `observation.images.top`・関節角 `observation.state`（5 次元）・指令 `action`（5 次元）・タスク文（`/task` の値）、として LeRobotDataset に追加する
- 結果は 32 エピソード・10736 フレーム（1 エピソード約 335 フレーム）・タスク文 4 種類

#### `model.py` — SmolVLA + Flow Matching のモデル
学習（Colab）と推論（`infer.py`）の両方で import する。
- `SinusoidalTimeEmbedding`: Flow Matching の時刻 t（0〜1）を sin/cos のベクトルにする
- `TransformerBlock`: self-attention（10 ステップの行動どうし）→ cross-attention（画像・文・関節角を参照）→ MLP の 1 層
- `FlowMatchingHead`: TransformerBlock を 4 層重ね、「ノイズから行動へ向かう速度」を予測する
- `RealVLMEncoder` / `load_vlm_encoder()`: SmolVLM2-500M を読み込んで凍結し、画像とタスク文を特徴量にする。画像のタイル分割はしない（`do_image_splitting=False`）
- `SmolVLA`: 全体をまとめるクラス
  - `compute_loss()`（学習）: ノイズ x0 と正解の行動 a の間の点 x(t) = (1 − t) × x0 + t × a で、予測した速度と a − x0 の二乗誤差をとる
  - `compute_loss_from_hidden()`（学習）: 事前計算した VLM の出力から同じ loss を計算する
  - `sample_actions()`（推論）: x0 から始め、x ← x + vθ(x, t, 条件) × 0.1 を 10 回くり返して行動を作る（Euler 法）
- 学習するのは action head・VLM 出力の射影層・関節角の射影層だけで、VLM は凍結したまま

#### `notebooks/train.ipynb` — Colab での学習
1. LeRobot v0.6.0 のインストール（変換と同じ版。torch を読み込む前に入れる）
2. GPU（T4）の確認
3. `crane_lang_dataset.zip` と `model.py` のアップロード・解凍
4. SmolVLA の組み立て（VLM は凍結、action head は 4 層・hidden 256）
5. データセットの読み込み（parquet と動画を先頭から順にまとめてメモリに読む）
6. action の正規化（LeRobot が変換時に計算した mean / std を使う）
7. VLM の出力を全フレーム分 1 回だけ計算して GPU に置く（VLM は凍結なので学習中に変わらない）
8. 学習（AdamW、lr 3e-4、warmup → cosine、batch 64、10000 step ≈ 60 周）。タスク文が効くのは動き出しの数秒だけなので、各エピソードの最初の 60 フレームを 5 倍の頻度でサンプリングする
9. （8.5 章）同じ観測に 4 種類のタスク文を入れて、joint1（向き）が指示した色のブロックの方へ変わるか確認する
10. loss のグラフ表示と、`smolvla_ckpt.pt` の保存・ダウンロード

## 実行方法

### 前提
- Docker Desktop（Mac の場合は Apple Silicon でも動く。イメージは amd64 なのでエミュレーションで動作する）
- Google アカウント（Colab で学習するため）
- コマンドの実行場所は 3 か所ある。**`docker ...` は Mac のターミナル**、`pixi run sim` など画面を出すものは **noVNC のターミナル**、学習は **Colab**

### 0. コンテナの準備（初回のみ）
```bash
# Mac のターミナル（プロジェクトのディレクトリで）。プロジェクトをコンテナの ~/work にマウントする
docker run -d --name crane --platform linux/amd64 -p 6080:80 --shm-size=512m \
  -v "$PWD":/home/ubuntu/work airobotbook/ros2-desktop-ai-robot-book-humble:latest
# 2 回目以降は docker start crane

# コンテナに pixi を入れ、自作パッケージをビルドする
docker exec -u ubuntu crane bash -c 'curl -fsSL https://pixi.sh/install.sh | bash'
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run build
```
ブラウザで http://localhost:6080/vnc.html を開く（パスワード `ubuntu`）。

以下、Mac のターミナルからのコマンドは `docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run <タスク>` の形で実行する（下では `pixi run <タスク>` と略す）。

### 1. シミュレーションを起動する（noVNC のターミナル）
```bash
cd ~/work && pixi run sim
```
Gazebo と RViz が開き、テーブル上にアーム・赤/青のブロック・緑/黄の置き場が表示される。

### 2. デモを収集する（Mac のターミナル、Gazebo は起動したまま）
```bash
pixi run demo --episode 0   # お試しで 1 回だけデモを流す（記録しない。0〜7 で 8 条件のどれかになる）
pixi run record             # デモ 32 回（8 条件 × 4）を data/raw/ep0〜ep31 に記録する（約 20 分）
```

### 3. データを変換する（Mac のターミナル）
```bash
pixi run convert      # data/raw → data/interim/crane_lang（LeRobotDataset）
pixi run zip-dataset  # Colab にアップロードする crane_lang_dataset.zip を作る
```

### 4. 学習する（Colab）
1. Colab で `notebooks/train.ipynb` を開き、ランタイムを T4 GPU にする
2. 上から順に実行し、3 章で `crane_lang_dataset.zip` と `model.py` をアップロードする
3. 8.5 章で、タスク文に合わせて joint1 が変わることを確認する
4. 最後にダウンロードされる `smolvla_ckpt.pt` を `checkpoints/smolvla_ckpt.pt` に置く

### 5. 推論する（Mac のターミナル、Gazebo は起動したまま）
```bash
# タスク文（--block / --target）とブロックの並び（--layout 0 / 1）を選ぶ
pixi run infer --block blue --target green --layout 0
pixi run infer --block red --target yellow --layout 0
docker exec crane pkill -f infer.py    # 止めるとき
```
1 回の推論に約 9〜10 秒かかるため、アームは「1 秒動いて約 9 秒止まる」を繰り返す。終了判定は無いので、置いた後は止めるまで動き続ける。

### 6. 動画を作る
Mac の画面収録（Command + Shift + 5）で noVNC の画面を撮り、`video/raw1.mov`（指示 1）・`video/raw2.mov`（指示 2）に置いてから:
```bash
pixi run video   # video/lang_pick_place_2x.mp4（静止区間を 2 秒に短縮・2 倍速、下部に指示文、上部に赤字「2倍速再生」）を作る
```

## pixi のタスク一覧
| タスク | 実行場所 | 内容 |
|---|---|---|
| `build` | コンテナ | 自作パッケージ crane_pp を colcon でビルド |
| `sim` | noVNC | Gazebo + RViz を起動 |
| `demo --episode N` | コンテナ | デモの動きを 1 回流す（N で条件が変わる） |
| `record` | コンテナ | デモ 32 回を rosbag に記録 |
| `convert` | コンテナ | rosbag → LeRobotDataset |
| `zip-dataset` | コンテナ | Colab 用に zip にまとめる |
| `infer --block B --target T --layout L` | コンテナ | 学習済みポリシーで推論 |
| `video` | コンテナ | 画面収録 2 本を 2 倍速の mp4 にする |

## 結果
- ブロックの並び layout 0（赤が (0, −0.1)、青が (0.1, −0.1)）で、指示 1「青 → 緑」・指示 2「赤 → 黄」とも、指示どおりのブロックを指示どおりの置き場に運べた（動画）
- 学習: 10000 step・batch 64（約 60 周）。loss は 2.74 → 0.019
