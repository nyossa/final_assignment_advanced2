# PLAN

CRANE+ V2 を SmolVLA（Flow Matching）で動かし、Gazebo 上で**言語で指示した色のブロックを、指示した色の置き場へ運ぶ**。
応用講座1 の最終課題（固定位置のブロック 1 つ → 固定の置き場）を発展させる。手順は応用1 と同じ（準備 → シム → デモ収集 → 変換 → 学習 → 推論・動画 → レポート）。

## 現在の状況（2026-12-13 更新）
- **今ここ: 0. 準備 の「コンテナでビルド」→ 1・2 の Gazebo での動作確認（ユーザーがコンテナで実行）**
- コード・設定・資料の作り替えは完了（下の `[x]`）。Gazebo では未確認。
- Claude のサンドボックスからは docker に接続できないため、コンテナでの実行はユーザーが行い、結果（ログ・成功したか）を Claude に伝える。
- git push はしない（タスク完成後にユーザーが行う）。

## 方針
- コンテナ: `airobotbook/ros2-desktop-ai-robot-book-humble:latest`（amd64。Mac ではエミュレーション）。画面は http://localhost:6080/vnc.html（パスワード `ubuntu`）。
- ROS2 はイメージに apt で入っているものを使う。pixi は変換・推論の Python 環境と task 定義に使う（`convert`: Python 3.12 + LeRobot v0.6.0、`infer`: Python 3.10 + torch CPU）。
- 応用1 から使い回すもの: sim.launch.py、model.py、train.ipynb の学習ループ、rosbag2lerobot.py・infer.py の骨組み、pixi の環境。
- 応用1 から変えるもの:
  - world にブロック 2 つ（赤・青）と置き場 2 つ（緑・黄）を置く。ブロックの 2 か所の置き場所は、エピソードごとに赤と青を入れ替える。
  - デモ軌道は手で決めた関節角ではなく、**同次変換（第2回）＋逆運動学（第3回）** で 8 条件ぶんを自動で作る。
  - 指示文をエピソードごとに変え、`/task` トピックで rosbag に記録して、データセットの `task` に入れる。
- 学習は Colab T4 で最大 25 分（応用1 と同じ）。条件が 8 通りに増えるので、デモは 32 エピソード（8 条件 × 4）にする。

## 共通の取り決め
- state / action: `[joint1, joint2, joint3, joint4, gripper]`（5 次元）
- 画像: 俯瞰カメラ 1 台、`observation.images.top`（256x256）
- 指示文: `"pick up the {block} block and place it on the {target} target"`（block: red / blue、target: green / yellow）
- ブロックの置き場所（world 座標）: slot0 = (0, -0.1)、slot1 = (0.1, -0.1)。layout 0 は赤が slot0、layout 1 は入れ替え
- 置き場: green = (0, 0.1)、yellow = (0.1, 0.1)
- エピソード番号 → 条件: layout = ep % 2、block = [red, blue][(ep // 2) % 2]、target = [green, yellow][(ep // 4) % 2]
- fps: 10、chunk_size: 10

## ファイル構成
```
README.md / CLAUDE.md / SPEC.md / PLAN.md / pixi.toml / .gitignore
config/sim.yaml                 # 色・位置・関節名・トピック・IK の寸法・デモの段階ごとの秒数（1 か所に集約）
ros2_ws/src/crane_pp/           # 自作パッケージ（ament_python）
  launch/sim.launch.py          # イメージ内の crane_plus_with_table を複製し、world 差し替えと画像ブリッジを追加（応用1 のまま）
  worlds/pick_place.sdf         # テーブル・赤/青ブロック・緑/黄の置き場・俯瞰カメラ
  package.xml / setup.py / setup.cfg / resource/crane_pp   # ament_python の定型
  crane_pp/demo.py              # 同次変換＋逆運動学でデモ軌道を作って publish、指示文を /task に流す
  crane_pp/infer.py             # 指示文を引数で受け取り、学習済みポリシーで推論して指令を publish
scripts/rosbag2lerobot.py       # rosbag → LeRobotDataset（/task を task に入れる）
model.py                        # SmolVLA + Flow Matching（応用1 のまま）
notebooks/train.ipynb           # Colab T4 学習（応用1 からデータセット名だけ変更）
data/raw/ data/interim/ checkpoints/   # gitignore 対象
video/                          # 画面収録（raw1.mov・raw2.mov）と 4 倍速の提出動画（lang_pick_place_4x.mp4）
report/                         # 説明資料（PAI応用2最終課題_アカウント名.pdf）とその原稿
```

## 実装手順

### 0. 準備
- [x] 応用1 のプロジェクトを複製し、応用1 専用の成果物（レポート・動画・データ・チェックポイント）を削除する（応用1 のものは `../../0_PhysicalA講座応用1_final_assignment/` に残っている）
- [x] SPEC.md・CLAUDE.md・PLAN.md・README.md を応用2 用に書き直す
- [x] pixi.toml を応用2 用に直す（record を 32 エピソード・/task 付きに、demo・infer に引数、データセット名 crane_lang、video を 2 本つなぎの 4 倍速に）
- [x] package.xml・setup.py からメールアドレスを外し、std_msgs の依存を追加する
- [x] `.gitignore` で mp4 も対象外にする（動画は YouTube で提出）
- [ ] **← 今ここ** コンテナを起動し、`pixi run build` で crane_pp をビルドし直す（build / install は削除したため）

```bash
# Mac のターミナル（プロジェクト直下で）。まず crane がどこをマウントしているか確認する
docker inspect crane --format '{{range .Mounts}}{{.Source}}{{end}}'
# ↑ がこのフォルダ（…/final_assignment_advanced2_private）でなければ作り直す（同じなら docker start crane だけでよい）
docker rm -f crane
docker run -d --name crane --platform linux/amd64 -p 6080:80 --shm-size=512m \
  -v "$PWD":/home/ubuntu/work airobotbook/ros2-desktop-ai-robot-book-humble:latest
docker exec -u ubuntu crane bash -c 'curl -fsSL https://pixi.sh/install.sh | bash'
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run build
```

### 1. シミュレーション環境
- [x] `config/sim.yaml` を作り直す（色・位置・IK の寸法・デモの段階ごとの秒数）
- [x] `pick_place.sdf` に青ブロック・黄の置き場を追加する
- [ ] `pixi run sim` で起動し、赤・青のブロックと緑・黄の置き場が表示されることを確認する

1-1. シミュレーション起動（noVNC の Terminator で手入力）
```bash
source ~/.bashrc
cd ~/work && pixi run sim
```
確認すること:
- ロボットの右手側（-y）に赤ブロック (0, -0.1) と青ブロック (0.1, -0.1)、左手側（+y）に緑 (0, 0.1) と黄 (0.1, 0.1) の置き場がある
- 俯瞰カメラ画像（`ros2 run rqt_image_view rqt_image_view /image_raw`）に 4 つとアームが映っている

### 2. デモ収集
- [x] `demo.py` を作り直す（同次変換＋逆運動学で 8 条件の軌道を作る、`/task` に指示文を流す）
  - 確認: Mac 上で関数だけ動かし、8 条件すべてで関節の可動範囲内、掴む姿勢が応用1 の値と一致することを確認した
- [ ] `pixi run demo --episode 0〜7` で 8 条件すべてが成功することを確認する（下の 2-1）
- [ ] `pixi run record` で 32 エピソードを `data/raw/` に記録する（下の 2-2）

2-1. 8 条件を 1 回ずつ流す（Gazebo は起動したまま、Mac のターミナル。1 回 実時間 約 35 秒）
```bash
for i in 0 1 2 3 4 5 6 7; do docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run demo --episode $i; done
```
確認すること:
- ログの指示文どおりの色のブロックを掴み、指示どおりの色の置き場に置けている
- 運ぶときに、もう 1 つのブロックに当たっていない（当たるなら `config/sim.yaml` の `carry_joints` を調整）
- 掴めない・ずれるときは `grasp_offset`・`grasp_z` を調整する

2-2. 本番の 32 エピソードを記録する（約 20 分）
```bash
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run record
```
確認すること: 途中の Gazebo で毎回成功している（失敗したエピソードは番号を控えて data/raw から消す）。終わったら `ls data/raw` で ep0〜ep31 が並ぶ。

### 3. データ変換
- [x] `scripts/rosbag2lerobot.py` を直す（`/task` を読んで task に入れる）
- [ ] `data/interim/crane_lang` に変換し、指示文が 4 種類入っていることを確認する
- [ ] データセットを zip にする（`crane_lang_dataset.zip`）

```bash
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run convert
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run zip-dataset
```
確認すること: `episode N: ○○ frames from data/raw/epN: "pick up the ..."` が 32 行出て、指示文がエピソードごとに変わっている。

### 4. 学習
- [x] `notebooks/train.ipynb` のデータセット名を `crane_lang` に変え、指示文の種類を表示するようにする
- [ ] Colab で学習し、チェックポイントを `checkpoints/smolvla_ckpt.pt` に置く

手順は応用1 と同じ:
4-1. Colab で `notebooks/train.ipynb` を開き、ランタイムを **T4 GPU** にする
4-2. 上から順に実行する。3章で `crane_lang_dataset.zip` と `model.py` を選ぶ。5章で `meta.tasks` に 4 種類の指示文が出ることを確認する
4-3. 9章でダウンロードされた `smolvla_ckpt.pt` を `checkpoints/` に置く
4-4. 終わったら「ランタイム → ランタイムを接続解除して削除」

### 5. 推論・動画
- [x] `infer.py` を直す（`--block`・`--target`・`--layout` で指示文とブロックの並びを選ぶ）
- [ ] 指示どおりの色のブロックを、指示どおりの置き場に運べることを確認する
- [ ] 指示を変えた 2 回を撮り、4 倍速の動画にする
- [ ] YouTube にアップロードする（限定公開以上、タイトル `PAI最終課題_アカウント名`）

5-1. 推論（Gazebo は起動したまま、Mac のターミナル）。同じ並び（layout 0）で指示だけ変えた 2 回を撮る
```bash
# 1 回目: 青 → 緑
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run infer --block blue --target green --layout 0
# 止めるとき（別のターミナル）
docker exec crane pkill -f infer.py
# 2 回目: 赤 → 黄
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run infer --block red --target yellow --layout 0
```
5-2. それぞれ Mac の画面収録（Command + Shift + 5）で撮り、`video/raw1.mov`・`video/raw2.mov` に置く（画面の整え方は応用1 と同じ: 左 Gazebo・右 RViz）
5-3. つなげて 4 倍速にする（下部に指示文、上部に「4倍速再生」が入る）
```bash
docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run video
```
5-4. YouTube の概要欄に、4 倍速であること・2 つの指示文を書く

### 6. レポート・提出（提出物）
- [ ] README.md に結果（動画リンク・成功したか）を追記する
- [ ] `report/` に説明資料（概要・目的・応用講座で学んだことの使いどころ・工夫した点・結果・課題）を作り、`PAI応用2最終課題_アカウント名.pdf` にする
- [ ] （ユーザーが行う）GitHub に応用2 用の公開リポジトリを作って push する。今の origin は応用1 の private リポジトリで、過去のコミット履歴にメールアドレスが残っているため、履歴を引き継がない新しいリポジトリにするのがよい

## リスク
- 運ぶときにもう 1 つのブロックに当たる → `carry_joints` で高く持ち上げる（持ったブロックの底が約 7cm）。
- 斜め 45 度の位置のブロックをうまく掴めない → ブロックの向き（yaw）をロボットの方へ合わせて置いている。だめなら `grasp_offset` を調整。
- 条件が 8 倍になり、同じ学習時間では指示に従わない（どちらかに偏る）可能性 → まずは 25 分で試し、だめなら次を検討する: エピソードを増やす、2 回に分けて学習する。
