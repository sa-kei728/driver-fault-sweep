# インターフェース一覧

汎用ピン系36種、汎用IF22種、ストレージ8種を洗い出しました。優先度はすべて仮です。各段階に着手する前に、この表で見直します。

洗い出しの元は、[Zephyr v4.5.1](https://github.com/zephyrproject-rtos/zephyr/tree/v4.5.1/drivers)と[Linux](https://github.com/torvalds/linux/tree/master/drivers)のドライバの分類です(2026年12月29日に確認)。どちらにも分類がない特殊なもの(ISO 7816、Wiegandなど)は、必要になったら行を足します。

## 表の見方

- **既存の土台:** 基板なしで動かすための部品。Zはv4.5.1のZephyr、Lは2026年12月のLinux、QはQEMU。「なし」は、ドライバのファイル名を検索して見当たらなかったという意味。
- **高:** 土台があり、「k回目だけ失敗」の考え方をそのまま使え、対象の部品が多い。SPI NOR Flashは土台がないが、仮想Flashに必要なので高とした。
- **中:** 土台か進行中の提案があるが、失敗の種類や判定を新しく決める必要がある。
- **低:** 土台がないか、対象が限られる。使いたい部品が出てから考える。
- **見送り:** 専用の環境や機材が前提で、個人の開発に合わない。

優先度と、失敗の例は、下書きをしたエージェントの判断です。

## 汎用ピン系

GPIOと共用のピンや、低速の専用ピンにつなぐものです。

| インターフェース | つなぐ相手の例 | 既存の土台 | 起こしたい失敗の例 | 優先度(仮) |
| --- | --- | --- | --- | --- |
| I2C | センサー、電源IC | Z: i2c\_emul / L: i2c-stub | NACK、転送エラー | 高(v0.1) |
| SPI | センサー、Flash、無線IC | Z: spi\_emul / L: なし | 転送エラー、化けた値 | 高 |
| GPIO | ボタン、リセット線、割り込み線 | Z: gpio\_emul / L: gpio-sim | 割り込みの抜け、連続発生 | 高 |
| UART(RS-232、RS-485) | GNSS、モデム | Z: uart\_emul(エラー設定あり) / L: pty | 途中切れ、受信エラー | 高 |
| SMBus、PMBus | 電池、電源IC | Z: テスト用のみ / L: i2c-stub | チェックコードの不一致 | 中 |
| I3C | 新しいセンサー | Z: [PR #108614](https://github.com/zephyrproject-rtos/zephyr/pull/108614)(未マージ) / L: なし | 割り込み通知の抜け、アドレス割り当ての失敗 | 中 |
| QSPI、OSPIなど(MSPI) | 外付けFlash、RAM | Z: mspi\_emul / L: なし | 転送エラー、モード切り替えの失敗 | 中 |
| CAN、CAN FD | 車載機器、産業機器 | Z: can\_loopback、can\_fake / L: vcan | 送信失敗、バスオフ | 中 |
| ADC | 電圧、アナログセンサー | Z: adc\_emul / L: iio\_simple\_dummy | 範囲外、変換エラー | 中 |
| PWM | ファン、サーボ、調光 | Z: pwm\_fake / L: なし | 設定の拒否 | 中 |
| DAC | アナログ出力 | Z: dac\_emul / L: なし | 設定の拒否 | 低 |
| コンパレーター | しきい値の検出 | Z: comparator\_fake\_comp / L: なし | 誤検出、抜け | 低 |
| 1-Wire | 温度センサー、ID | Z: w1\_test(試験用) / L: w1-gpio(実ピン用) | 応答なし、CRC不一致 | 低 |
| パルス入出力 | LEDテープ、赤外線リモコン | Z: pulse\_io\_loopback / L: rc-loopback(赤外線) | 波形の途中切れ | 低 |
| カウンター、エンコーダー | モーター、回転つまみ | Z: counter\_native\_sim(時計用) / L: なし | 数え落とし | 低 |
| キーマトリクス、タッチ | 入力装置 | Z: gpio\_emul、i2c\_emulで代用 | 同時押し、取りこぼし | 低 |
| I2S、TDM | 音声コーデック | Z: i2s\_native\_sim / L: snd-aloop | データの不足、あふれ | 低 |
| PDM | デジタルマイク | Z: dmic\_native\_sim / L: なし | データの不足 | 低 |
| 並列バス(8080系、MIPI DBI) | 小型の表示器 | Z: なし / L: なし | 書き込みの失敗 | 低 |
| MDIO | EthernetのPHY | Z: なし / L: なし | 応答なし、リンク断 | 低 |
| eSPI | PCの組み込みコントローラ | Z: espi\_emul / L: なし | 通信エラー | 低 |
| PS/2 | キーボード、マウス | Z: なし / L: なし | パリティエラー | 低 |
| PECI | Intel CPUの温度取得 | Z: なし / L: なし | 応答なし | 低 |
| LIN | 車のドアや座席の制御 | Z: なし / L: なし | 応答なし、チェックサム不一致 | 低 |
| SENT | 車載センサー(片方向) | Z: なし / L: なし | CRC不一致 | 低 |
| PSI5 | エアバッグなどの車載センサー | Z: なし / L: なし | 通信エラー | 低 |
| DALI | 照明の制御 | Z: なし / L: なし | 応答なし | 低 |
| PPS | GNSSの1秒信号 | Z: なし / L: pps\_gen-dummy | 信号の抜け | 低 |
| SPMI | スマートフォン向けの電源IC | Z: なし / L: なし | 転送エラー | 低 |
| SoundWire | 音声コーデック | Z: なし / L: sdw-mockup | 同期外れ | 低 |
| SLIMbus | 音声コーデック(旧世代) | Z: なし / L: なし | 転送エラー | 見送り |
| HDMI CEC | テレビとの連動 | Z: なし / L: vivid | 応答なし | 見送り |
| SWD、JTAG | マイコンの書き込み、デバッグ | Z: なし / L: なし | 接続の失敗 | 見送り |
| FSI | IBM系サーバーの保守用 | Z: なし / L: なし | 転送エラー | 見送り |
| SIOX | 一部の産業機器 | Z: なし / L: なし | 転送エラー | 見送り |
| GPIB | 計測器 | Z: なし / L: なし | タイムアウト | 見送り |

ModbusやDMX512はUARTの上の通信規約なので、UARTの行に含めます。

## 汎用IF

専用の回路や高速な信号線を使うものと、無線です。

| インターフェース | 既存の土台 | 起こしたい失敗の例 | 優先度(仮) |
| --- | --- | --- | --- |
| USB(デバイス、ホスト) | Z: 仮想バスと仮想コントローラ / L: dummy\_hcd、usbip | 途中の抜き差し、転送の拒否 | 中 |
| SD、eMMC、SDIO | Z: v4.5.1より後に追加。RAMとファイルに対応 / Q: SDカード | カード抜き、書き込みエラー | 中 |
| Ethernet | Z: eth\_native\_tap / L: tun、netdevsim | リンク断、パケット落ち | 中 |
| PCIe | Z: なし / L: pci-epf-test / Q: [edu](https://github.com/qemu/qemu/blob/master/docs/specs/edu.rst) | DMAエラー、割り込みの抜け | 低 |
| NVMe | Q: NVMe / L: nvmet loop | タイムアウト | 低 |
| SATA、SCSI | L: scsi\_debug | 読み書きエラー | 低 |
| USB Type-C、USB PD | Z: 充電検出ICの1種のみ / L: なし | 電力交渉の失敗 | 低 |
| MIPI CSI-2(カメラ) | Z: video\_emul\_imager / L: vivid | フレーム落ち | 低 |
| MIPI DSI(表示器) | Z: dsi\_test(試験用) / L: vkms(表示全般) | 初期化の失敗 | 低 |
| HDMI、DisplayPort | L: vkms(表示全般) | 抜き差し | 低 |
| Bluetooth | Z: なし / L: hci\_vhci | 切断、応答なし | 低 |
| Wi-Fi | Z: hwsim、native\_sim / L: mac80211\_hwsim | 切断、認証の失敗 | 低 |
| IEEE 802.15.4(Threadなど) | Z: なし / L: mac802154\_hwsim | パケット落ち | 低 |
| LoRa | Z: lora\_fake / L: なし | 送信の失敗 | 低 |
| NFC | Z: なし / L: nfcsim | 読み取り中の離脱 | 低 |
| UFS | Z、Lともなし | 読み書きエラー | 見送り |
| USB4、Thunderbolt | Z、Lともなし | 抜き差し | 見送り |
| CXL | Z、Lともなし | 転送エラー | 見送り |
| InfiniBand、RapidIO | Z、Lともなし | 転送エラー | 見送り |
| FireWire、PCMCIA | Z、Lともなし | 抜き差し | 見送り |
| MOST | Z、Lともなし | 同期外れ | 見送り |
| virtio | Z、Lとも仮想環境用のドライバあり | 応答なし | 見送り |

## ストレージ

| 種類 | 既存の土台 | 起こしたい失敗の例 | 優先度(仮) |
| --- | --- | --- | --- |
| 内蔵Flash(NOR) | Z: flash\_simulator / L: mtdram | 書き込み中、消去中の電源断 | 高 |
| SPI NOR Flash | Z: 部品のエミュレータはなし | 書き込み許可の忘れ、完了待ちの漏れ | 高 |
| QSPI、OSPIのNOR Flash | Z: flash\_mspi\_emul\_device | モード切り替えの失敗 | 中 |
| NAND Flash | Z: flash\_simulatorを拡張すれば不良ブロックも可 / L: nandsim | ビット反転、不良ブロック | 中 |
| SD、eMMC | 汎用IFの表と同じ | カード抜き | 中 |
| EEPROM | Z: eeprom\_simulator、at2x用 / L: i2c-stub | 書き込み中の電源断 | 低 |
| 電池で保持するRAM | Z: bbram\_emul | 電池切れによる消失 | 低 |
| ブロックデバイス全般 | Z: ramdisk、loopback\_disk / L: null\_blk、dm-flakey | 読み書きエラー | 低 |
