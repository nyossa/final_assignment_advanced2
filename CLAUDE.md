# CLAUDE.md

Physical AI 応用講座2 最終課題。Gazebo 上の CRANE+ V2 で、学習済み SmolVLA（Flow Matching）ポリシーが、言語で指示した色のブロックを指示した色の置き場へ運ぶ動画（1〜3分）を作る。応用講座1 の最終課題（固定位置のピック&プレース）を発展させたもの。

- 仕様・制約: @SPEC.md
- 手順と進捗: @PLAN.md

## 最優先ルール（必ず守る）
- **実装は必ずシンプルにする。** あとでユーザーがレビューする。抽象化・汎用化・エラー処理・オプションを足さない。
- **スクリプト数はできる限り少なくする。** PLAN.md の「ファイル構成」にないファイルは作らない。補助スクリプト（.sh など）は作らず、コマンドはこのファイルか pixi.toml の task に書く。
- `reference/` の資料に近い書き方にする。`reference/` は読むだけで編集しない。
- 動画でタスクを成功させるのは学習済みポリシーの推論結果。スクリプト動作で代替しない。
- 学習は Colab 無料枠 T4 で最大 30 分程度。
- **スクリプト・設定ファイルを作成/修正したら、各処理・各設定が「何のためか」を日本語コメントで書く。** レビュー時にコメントだけで流れが追えるようにする。
- **作業が終わったら、PLAN.md の該当タスクを随時 `[x]` にする。** 動作確認が必要なタスクは確認できてから付ける。
- **学習用のプロジェクトなので完璧を目指さない。** 動けば次のステップへ進み、細かな最適化や網羅的な検証に時間をかけない。

## コンテナ
講義資料（session4）と同じイメージを使う。crane_plus はイメージ内の `~/airobot_ws` にビルド済みなので clone・ビルドは不要。

```bash
# 起動（プロジェクトを ~/work にマウント）。ブラウザで http://localhost:6080 を開く（パスワード: ubuntu）
docker run -d --name crane --platform linux/amd64 -p 6080:80 --shm-size=512m \
  -v "$PWD":/home/ubuntu/work airobotbook/ros2-desktop-ai-robot-book-humble:latest
# 2回目以降
docker start crane
```

コンテナ内（noVNC のターミナル）で:
```bash
source ~/.bashrc
ros2 launch crane_plus_gazebo crane_plus_with_table.launch.py
```

## 実行手順（コマンドは pixi.toml の task にまとめてある）
**実行場所に注意**: `docker ...` で始まるコマンドは Mac のターミナルで実行する（noVNC の中には docker は無い）。
`pixi run sim` など Gazebo の画面を出すものは noVNC の Terminator で実行する。

コンテナ内では `~/work` で実行する。pixi は初回だけ講義と同じ手順で入れる:
`curl -fsSL https://pixi.sh/install.sh | bash && source ~/.bashrc`

| 場所 | コマンド | 内容 |
|---|---|---|
| コンテナ | `pixi run build` | 自作パッケージ crane_pp をビルド（launch / world を変えたら再実行） |
| コンテナ | `pixi run sim` | Gazebo + RViz を起動（ブロック 2 つ・置き場 2 つ・俯瞰カメラ入り） |
| コンテナ | `pixi run demo --episode N` | デモを 1 回流す（軌道の確認用。記録しない。N で条件が変わる） |
| コンテナ | `pixi run record` | デモ 32 回（8 条件 × 4）を `data/raw/ep0〜ep31` に記録 |
| コンテナ | `pixi run convert` | rosbag → `data/interim/crane_lang`（LeRobotDataset） |
| コンテナ | `pixi run zip-dataset` | Colab 用に `crane_lang_dataset.zip` を作る |

| Colab | `notebooks/train.ipynb` | zip と `model.py` をアップロードして学習 → `checkpoints/smolvla_ckpt.pt` に置く |
| コンテナ | `pixi run infer --block B --target T --layout L` | 学習済みポリシーで推論（`pixi run sim` を起動した状態で） |
| コンテナ | `pixi run video` | 画面収録 `video/raw1.mov`・`raw2.mov` をつなげて 4 倍速の `video/lang_pick_place_4x.mp4` にする |

Mac には pixi などを入れない（Mac を汚さないため）。pixi のコマンドはすべてコンテナ内で実行し、Mac のターミナルからは `docker exec -u ubuntu -w /home/ubuntu/work crane /home/ubuntu/.pixi/bin/pixi run <task>` で呼ぶ。
Claude の Bash（サンドボックス）からは docker に接続できないので、コンテナでの作業はユーザーに頼む。

## 知見
（Step 完了ごとに追記する。応用1 で得たものも残している）
- Gazebo は Ignition Fortress。
- イメージ内の crane_plus（`~/airobot_ws`）は 2024-09 版（19c1d60）で、GitHub の humble ブランチ最新版とは違う。`crane_plus_with_table.launch.py` は world が `table.sdf`（`wood_cube_5cm` 入り）に固定で、`world_name` 引数もカメラ画像のブリッジも無い。なので sim.launch.py は include ではなく複製して、world と画像ブリッジだけ変えている。参照はイメージ内のソースを正とする。
- 関節名・コントローラ・可動範囲は、イメージ内の `crane_plus_controllers.yaml` と `crane_plus.urdf.xacro` で確認し、GitHub 版と同じだった（arm: `crane_plus_joint1〜4`、gripper: `crane_plus_joint_hand`）。古い版には `crane_plus_joint_endtip` があるが、state / action は関節名で選ぶので影響しない。グリッパ値は physicalai_teleop と同じ（open -0.5236 / close 0.1745）。
- 講義の infer.py では関節名が `[joint1, joint2, joint4, joint3]` の順になっており、`/joint_states` の並び順は当てにならない。state / action は必ず関節名で並べ替える。
- 俯瞰カメラ（ogre2、256x256）はシム時間で 10Hz を抜けなく出す。シムは実時間の約 0.7 倍なので、実時間では約 7Hz。
- エミュレーション上では Python 製の `ros2 topic hz` が画像の受信に追いつかず、0.3〜0.6Hz と低く出る。画像の頻度は `ign topic -e -t /image_raw` の枚数で測る（PLAN.md 1-3 ①）。
- `-it` なしの `docker exec` では Ctrl+C が効かないことがあるので、計測コマンドには `timeout` を付ける（終了時の `failed to initialize wait set` は無害）。
- Fortress の `ign topic` には `-f`（頻度表示）オプションが無い。
- LeRobot v0.6.0 は LeRobotDataset を使うのに `lerobot[dataset]` の追加依存が必要（無いと `'datasets' is required but not installed`）。Colab では `lerobot[dataset,smolvla]` を入れる。
- LeRobot v0.6.0 は動画を AV1（SVT-AV1）でエンコードする。Colab の torchcodec では AV1 を読めず `Could not push packet to decoder` になるので、学習時は `LeRobotDataset(..., video_backend="pyav")` で読む。
- Colab の `files.upload()` は、同名ファイルがあると `model (1).py` のような別名で保存する。古いファイルが残って import されるので、アップロード前に消す。
- 推論（コンテナの CPU）は 1 回約 9〜10 秒。初期ノイズがランダムだと推論ごとの結果のぶれが大きく、joint1 がブロックの真上に収束しなかったので、推論時は初期ノイズを 0 に固定する。
- 推論した指令が学習データの範囲を超えると（例: joint1 = +2.15）、見たことのない状態になってそこで止まる。指令はデモの関節角の範囲に clip する。
- Python の推論ノードは、エミュレーション上では画像の受信が追いつかない。購読の列（depth）を 1 にして、header.stamp で「前の chunk の実行後の観測」かを確認してから推論する。古い画像だと、推論が段階の違う 2 つの動きを交互に出した。
- SmolVLM2 の processor は既定で画像を拡大・タイル分割するので、256x256 でも画像トークンが非常に多くなり、T4・batch=8 で OOM になった。`do_image_splitting=False` で 1 枚 64 トークンにする。
- SmolVLM2 の processor に batch>1 で画像を渡すときは `images=[[img0], [img1], ...]`（サンプルごとのリスト）にする。平らなリストだと画像数が合わないエラーになる。
- 変換は、rosbag の受信時刻（実時間）で 10fps に区切る（講義の rosbag2lerobot.py と同じ）。シムが実時間の約 0.7 倍なので、1 エピソード約 285 フレームになる。
- Mac 側でファイルを編集した直後、コンテナから `No such file or directory` で見えなくなることがある（Docker Desktop のファイル共有がファイルの置き換え保存を追えないため）。`docker restart crane` でマウントを読み直すと直る。Claude が編集するときは、置き換え保存ではなく Python の `open(p, "w")` でその場で上書きすると、この問題を避けられる。
- 応用1 では、URDF の寸法から求めた関節角のままで、物理接触だけで掴んで置き場に置けた（DetachableJoint は不要）。応用2 の逆運動学は、この姿勢（ブロック (0, -0.1) に対し手首 (0, -0.09)・高さ 0.14）を同じ値で再現する。
- CRANE+ の関節の可動範囲（URDF、rad）: joint1 ±2.618、joint2 -1.825〜1.784、joint3 -2.556〜2.4、joint4 -1.84〜1.768。手先を真下に向けたまま手首を高く上げると joint4 が -1.84 を超えるので、運ぶ姿勢は関節角で直接決めている（sim.yaml の carry_joints）。
- 応用2 のデモは 1 回シム時間 22 秒（指令 440 個）。8 条件で同じ長さ。
