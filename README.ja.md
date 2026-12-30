# driver-fault-sweep

[English](README.md)

> Zephyrのドライバの通信を1回ずつ失敗させ、反応を判定するツールです。基板が手元にない状態でドライバを書く人のためのものです。

## 概要

通信が失敗したときのドライバの動作は、試しにくいものです。実機では狙って失敗を起こせず、手書きのテストでは抜けが出ます。このツールは、操作の中の転送を数え、1回ずつ順に失敗させて、次の4点を判定します。

1. **エラー返却:** 失敗した操作が、エラーを返したか。
2. **復帰:** 次の正常な読み取りで、正しい値に戻ったか。
3. **時間:** 決めた時間内に終わったか。
4. **残る値:** 操作の直後にドライバが返す値が、前の値か新しい値のどちらかで、2つが混ざっていないか。

**今の状態:** このバージョンはv0.3です。バージョンごとのできることと制限は、[リリース](https://github.com/sa-kei728/driver-fault-sweep/releases)にあります。1つのコマンドで、ドライバを動かすプログラムをビルドし、結果を表示します。操作の中の転送を1つずつ順に失敗させて4点を判定し、失敗なしでの値の確認、意図した動作の除外、部品の一覧の表示も行います。対象は、Zephyr v4.5.1の無改造のI2Cドライバ5つです。温度センサーのP3T1755、ADT7420、SB-TSI、時計MCP7940Nのメモリ、EEPROMのAT24を試します。初期化していない変数が偶然に正しく見えることがないように、ドライバを2通りにビルドして試します。P3T1755では、[部品定義](docs/ja/interfaces/part-definition.md)からエミュレータを作り、測定が終わるまで待たないドライバも不合格にします。

## はじめに

### 前提条件

- Ubuntu 24.04とZephyr v4.5.1。基板は要りません。汎用の開発ツールは [docs/ja/tools.md](docs/ja/tools.md) を参照してください。

### セットアップ

最初に1回だけ、[docs/ja/development.md](docs/ja/development.md) のとおりにZephyrを用意します。

### ドライバを試す

```sh
python3 scripts/zephyr.py sweep
```

オプション、表、終了コードは、[docs/ja/interfaces/command.md](docs/ja/interfaces/command.md) にあります。

## 開発

```sh
python3 scripts/check_docs.py
python3 scripts/check_requirements.py
python3 -m unittest discover -s tests
```

コーディングエージェントへの指示は [AGENTS.md](AGENTS.md)(英語)にあります。

## ドキュメント

- [企画書](docs/proposal.md)
- [要求仕様](docs/requirements.md)
- [対応候補のインターフェース一覧](docs/target-interfaces.md)
- [仕様: 転送を1つ失敗させ、転送を記録する](docs/ja/specs/F01-fault-injection.md)
- [仕様: 転送を1つずつ順に失敗させる](docs/ja/specs/F02-sweep.md)
- [仕様: ドライバを判定する](docs/ja/specs/F03-judgement.md)
- [仕様: 結果を示す](docs/ja/specs/F04-report.md)
- [仕様: 対象部品を一覧にする](docs/ja/specs/F05-devices.md)
- [仕様: 1つのコマンドで動かす](docs/ja/specs/F06-one-command.md)
- [仕様: 部品定義からエミュレータを作る](docs/ja/specs/F08-part-definition.md)
- [コマンドのインターフェイス](docs/ja/interfaces/command.md)
- [native_simで動くプログラムのインターフェイス](docs/ja/interfaces/program.md)
- [部品定義のインターフェイス](docs/ja/interfaces/part-definition.md)
- [開発環境](docs/ja/development.md)
- [開発ツール](docs/ja/tools.md)
- [エージェントハーネス](docs/ja/harness.md)
- [開発と保守のルール](docs/ja/rules.md)
- [脆弱性の報告](SECURITY.md)

## ライセンス

[Apache License 2.0](LICENSE)
