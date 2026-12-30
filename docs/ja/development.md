# 開発環境

[English](../development.md)

Zephyrを用意し、付属のP3T1755、ADT7420、SB-TSI、MCP7940N(メモリの部分)、AT24のドライバを試し、P3T1755の手書きのテストと、このツールのテストを動かす手順です。基板とZephyr SDKは不要です。Ubuntuのコンパイラでビルドし、普通のプログラムとして動かします(`native_sim/native/64`)。

## 用意

Ubuntu 24.04と、約2 GBの空き容量が必要です。

1. パッケージを入れます。管理者権限が要るのは、この手順だけです。

   ```sh
   sudo apt-get install git cmake ninja-build gcc device-tree-compiler patch python3-venv
   ```

2. Zephyr v4.5.1を用意します。ホームに `driver-fault-sweep-zephyr` フォルダを作り、Zephyr、`west`、Pythonのパッケージを入れます。フォルダの外で変わるのは、`pip` など、ホームにあるキャッシュだけです。フォルダがすでにあるときは、何もせずに止まります。

   ```sh
   python3 scripts/zephyr.py setup
   ```

やり直すときは、フォルダを消して手順2を繰り返します。別の場所に置くときは、このコマンドと下のコマンドに `--workspace <フォルダ>` を付けます。

## ドライバを試す

```sh
python3 scripts/zephyr.py sweep
```

無改造のドライバでプログラムをビルドし、バスの転送を1つずつ順に失敗させ、結果を示します。管理者権限は要りません。オプション、表、終了コードは、[コマンドのインターフェイス](interfaces/command.md)にあります。

不合格になるドライバがあるので、このコマンドは終了コード1で終わります。CIでは、ドライバの意図した動作のリストと、見つけた問題の一覧も渡します。ほかに何も見つからなければ、終了コード0で終わります。

```sh
python3 scripts/zephyr.py sweep --exemptions app/exemptions.json --known-problems app/known-problems.json
```

## 手書きのテストを動かす

```sh
python3 scripts/zephyr.py handwritten-tests
```

ビルドしたものは `build/` に入ります。別の場所に置くときは `--output <フォルダ>` を付けます。Zephyrか必要な道具がないと終了コード2で、次のどれかが成り立たないと終了コード1で終わります。

- `native_sim/native/64` でちょうど11件のテストが動き、すべて合格した。
- Zephyrのバージョンがv4.5.1である。
- `git status` で見て、Zephyrのソースに変更がない。

## ツールのテストを動かす

```sh
python3 scripts/zephyr.py tool-tests
```

`app/` のプログラムを、Zephyrの無改造のドライバと、`tests/native_sim/broken_drivers/` の壊したドライバ、`tests/native_sim/corrected_drivers/` の修正したドライバのそれぞれと一緒にビルドして動かし、受け入れ条件を確かめます。テストは `tests/native_sim/` にあります。`--workspace` と `--output` は、上と同じように使えます。

P3T1755には、ビルドのときに[部品定義](interfaces/part-definition.md)から作るエミュレータを使います。テストでは、このエミュレータでZephyrの手書きのテスト11件も動かし、手書きのエミュレータと判定を比較します。手書きのエミュレータを使うのは、この比較だけです。

GitHub Actionsも、用意、同じコマンドでのドライバの試験、両方のテストを動かします(`.github/workflows/zephyr.yml`)。

## Pythonのコードを検査する

Ruffは書き方と関数の複雑さを、mypyは型を検査します。設定は `pyproject.toml`、バージョンは `requirements-dev.txt` にあります。最初に1回だけ、リポジトリの `.venv` フォルダに入れます。

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

次に、リポジトリの一番上のフォルダで動かします。GitHub Actionsも、同じ3つのコマンドを動かします(`.github/workflows/docs.yml`)。

```sh
.venv/bin/ruff check
.venv/bin/ruff format --check
.venv/bin/mypy
```

`.venv/bin/ruff format` は、書式を直します。

## Twisterを呼ぶだけにしない理由

Twisterは、Zephyrのテストを動かすツールです。Zephyr v4.5.1では、スクリプトが付ける指定がないと、次の2つが起きます。

| ない指定 | 起きること |
|---|---|
| `--force-platform` | テストが32ビット版だけを許しているので、Twisterが対象から外す。0件しか動かないのに、終了コード0で終わる |
| `EXTRA_DTC_OVERLAY_FILE` | 64ビット版では、Zephyrが `boards/native_sim.overlay` を見つけない。センサーがない状態になり、ビルドに失敗する |
