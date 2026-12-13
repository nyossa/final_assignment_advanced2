---
paths:
  - "notebooks/**"
---

# Colab ノートブックのルール

- Google Colab 無料枠(T4 16GB)で動かす前提。pixi や devcontainer のファイルに依存させない。
- 依存はノートブック冒頭のセルで `pip install` する(Colab では pip が正しい。devcontainer の pip 禁止とは別扱い)。
- 冒頭で T4 GPU が使えることを確認し、無ければ明示的に止める。
- 学習時間は最大でも 30 分程度。本番学習の前に少数 step で 1step あたりの時間を計測し、そこから step 数を決める。
- モデルは `reference/basic_final_assignment.ipynb` の 8章(SmolVLA + Flow Matching)・9章(学習ループ・action 正規化)をベースにする。LIBERO 関連は使わない。
- データセット（zip）と model.py は手動でアップロードし、チェックポイントはブラウザにダウンロードする（Hugging Face Hub は使わない）。
