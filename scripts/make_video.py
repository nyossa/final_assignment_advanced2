# ==============================================================
# 提出動画を作る（pixi run video）
#   画面収録 2 本（video/raw1.mov・raw2.mov）を、次のように 1 本の mp4 にする:
#     1. 推論待ち（CPU 推論 1 回 約 9 秒）でアームが止まっている区間を、それぞれ 2 秒に縮める
#        （そのままだと 1 本 約 4 分半になり、2 本を 2 倍速にしても 3 分を超えるため）
#     2. 下部にその回の指示文、上部中央に赤字で「2倍速再生」を入れる（応用1 の動画と同じ）
#     3. 2 本をつなげて 2 倍速にする → video/lang_pick_place_2x.mp4
#   静止の判定はフレーム間の差分で行う。Gazebo 右下の実時間係数の数字は常に変わるため、
#   ffmpeg の mpdecimate（ほぼ同じフレームを間引くフィルタ）では静止と判定できなかった。
# ==============================================================
import subprocess

import av
import numpy as np

# 収録ファイルと、その回の指示文（README・PLAN の推論手順の 2 回と同じ。変えたらここも直す）
# 半角の「:」は ffmpeg がオプションの区切りと解釈してエラーになるため、全角の「：」を使う
CLIPS = [
    ('video/raw1.mov', '指示 1：pick up the blue block and place it on the green target'),
    ('video/raw2.mov', '指示 2：pick up the red block and place it on the yellow target'),
]
OUTPUT = 'video/lang_pick_place_2x.mp4'
PAUSE_KEEP = 2.0  # 止まっている区間を何秒まで残すか
MOTION_TH = 0.001  # 画素の何割が変わったら「動いている」とみなすか（静止時 0.0001〜0.0003、動作中 0.002 以上だった）
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'  # コンテナに入っている日本語フォント


def keep_intervals(path):
    """動画を小さな白黒で読み、残す区間 [(開始秒, 終了秒), ...] を返す.

    動いているフレームと、最後に動いてから PAUSE_KEEP 秒以内のフレームを残す。
    """
    intervals = []
    prev, last_motion, start = None, -1e9, None
    with av.open(path) as container:
        for frame in container.decode(video=0):
            t = float(frame.time)
            img = frame.to_ndarray(width=320, height=168, format='gray').astype(np.int16)
            # 前のフレームから明るさが 12 以上変わった画素の割合
            if prev is None or (np.abs(img - prev) > 12).mean() > MOTION_TH:
                last_motion = t
            prev = img
            keep = t - last_motion <= PAUSE_KEEP
            if keep and start is None:
                start = t
            elif not keep and start is not None:
                intervals.append((start, t))
                start = None
    if start is not None:
        intervals.append((start, t + 0.1))
    return intervals


def main():
    inputs, filters, labels = [], [], []
    for i, (path, caption) in enumerate(CLIPS):
        ivs = keep_intervals(path)
        kept = sum(b - a for a, b in ivs)
        print(f'{path}: {len(ivs)} 区間・{kept:.0f} 秒を残す')
        select = '+'.join(f'between(t,{a:.2f},{b:.2f})' for a, b in ivs)
        inputs += ['-i', path]
        # fps=30: 画面収録は可変フレームレートなので固定にする / select: 残す区間だけ選ぶ
        # setpts: 選んだフレームを詰めて時刻を振り直す / scale: 2 本の大きさをそろえる / drawtext: 下部に指示文
        filters.append(
            f"[{i}:v]fps=30,select='{select}',setpts=N/30/TB,scale=1920:-2,"
            f"drawtext=fontfile={FONT}:text='{caption}':fontcolor=white:fontsize=h/24:"
            f"x=(w-text_w)/2:y=h-text_h-h/30:box=1:boxcolor=black@0.6:boxborderw=10[v{i}]")
        labels.append(f'[v{i}]')
    # 2 本をつなぎ、2 倍速にして、上部中央に赤字で「2倍速再生」と注記を入れる
    filters.append(
        f"{''.join(labels)}concat=n={len(CLIPS)}:v=1:a=0,setpts=PTS/2,"
        f"drawtext=fontfile={FONT}:text='2倍速再生':fontcolor=red:fontsize=h/14:"
        f"x=(w-text_w)/2:y=h/30:box=1:boxcolor=white@0.7:boxborderw=12,"
        f"drawtext=fontfile={FONT}:text='推論待ちの静止区間は 2 秒に短縮':fontcolor=white:fontsize=h/36:"
        f"x=(w-text_w)/2:y=h/30+h/10:box=1:boxcolor=black@0.5:boxborderw=6")
    # -r 30: 30fps / -an: 音声なし / -pix_fmt yuv420p: YouTube などで再生できる色形式
    subprocess.run(['ffmpeg', '-y', *inputs, '-filter_complex', ';'.join(filters),
                    '-r', '30', '-an', '-pix_fmt', 'yuv420p', OUTPUT], check=True)
    print(f'saved: {OUTPUT}')


if __name__ == '__main__':
    main()
