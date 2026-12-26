# osmo-action-ble-rtmp

日本語 | [English](README.en.md)

DJI Osmo Action のライブ配信を、DJI MimoなしでRaspberry PiからBLE経由で開始／停止し、LAN内のブラウザで見るための構成。

動作確認はOsmo Action 3で行った。BLE制御ツール自体はAction 3/4/5 Pro/6とPocket 3対応をうたっているが、そちらは未検証。

```
[閲覧ページの開始ボタン]
        |
Raspberry Pi (proxy.py) --BLE--> Osmo Action 3
        ^                            |
        | RTMP (1935)                | Wi-Fi
   MediaMTX --HLS--> proxy.py (8080) --> ブラウザ
```

- 開始: PiがBLEでカメラに「Wi-Fiに接続してRTMP配信せよ」と指示する。配信が始まったら制御ツールは終了してよい（配信は継続する）
- 停止: 新しいBLEセッションから停止コマンドを送る
- 映像: MediaMTXがRTMPを受けてHLSに変換（再エンコードなし）。遅延は6〜7秒程度
- 実測（2026-12-26、Raspberry Pi 3 / Debian 13 arm64）: 1280x720/30fps、約4.2Mbps、H.264+AAC。開始ボタンから配信まで約25秒、停止まで約15秒

## 構成要素

| ファイル | 内容 |
|---|---|
| `proxy.py` | 閲覧ページ（Piカメラ／ATOM Cam／Action 3切替＋開始／停止ボタン）と制御API（`/action3ctl/status|start|stop`）。MediaMTXのHLS（127.0.0.1:8888）へのプロキシも兼ねる |
| `start-manual.sh` | ページを使わず手動で配信開始するスクリプト |
| `mediamtx-action3.example.yml` | MediaMTX側の設定例（RTMP受信を `action3` パスだけに制限） |

BLE制御そのものは [KevinCowleys/osmo-live](https://github.com/KevinCowleys/osmo-live)（MIT）を使う。本リポジトリには含めない。

## セットアップ

### 1. osmo-live をビルドする

Goが必要。Pi上でもビルドできる（Pi 3で数分）。

```bash
mkdir -p ~/osmo-live-trial && cd ~/osmo-live-trial
git clone https://github.com/KevinCowleys/osmo-live.git src
cd src && go build -o ../osmo-live .
```

BLEスキャンがsudoなしで動くか確認する（BlueZのD-Bus経由のため、通常は一般ユーザーで可能）。

```bash
cd ~/osmo-live-trial
echo 0 | ./osmo-live -scan -ssid dummy -password dummy -rtmp rtmp://127.0.0.1:1935/action3
# [1] OsmoAction3-XXXXXX (RSSI: -48) AA:BB:CC:DD:EE:FF のように出ればOK
```

### 2. Wi-Fi情報を置く

カメラが接続するWi-FiのSSIDとパスワードを、1行目SSID・2行目パスワードで置く。チャットやリポジトリには入れない。

```bash
printf 'SSID: '; read SSID; printf 'Wi-Fi password: '; read -s PASS; echo
printf '%s\n%s\n' "$SSID" "$PASS" > ~/osmo-live-trial/wifi.txt
chmod 600 ~/osmo-live-trial/wifi.txt
```

### 3. MediaMTX

`mediamtx-action3.example.yml` を参考に、RTMP受信と `action3` パス、投稿制限（LAN内から `action3` へのpublishのみ許可、閲覧はlocalhost経由のみ）を設定する。ファイアウォールで1935番をLAN内だけに開ける。ルーターのポート開放はしない。

### 4. proxy.py を起動する

```bash
RTMP_URL=rtmp://<PiのLAN IP>:1935/action3 \
OSMO_DEVICE=<カメラのBLEアドレス> \
python3 proxy.py 8080
```

環境変数:

| 変数 | 既定値 | 内容 |
|---|---|---|
| `RTMP_URL` | `rtmp://192.168.1.10:1935/action3` | カメラに指示する配信先。PiのLAN IPに合わせる |
| `OSMO_DEVICE` | （空） | カメラのBLEアドレス。空なら最初に見つかった機器 |
| `OSMO_DIR` | `~/osmo-live-trial` | osmo-liveバイナリとwifi.txtの場所 |
| `SERVE_DIR` | `~/serve` | 静的ファイル配信のルート |
| `OSMO_RES` / `OSMO_FPS` / `OSMO_BITRATE` | `720` / `30` / `4000` | 配信解像度・fps・kbps |

ブラウザで `http://<PiのLAN IP>:8080/mediamtx.html` を開き、「Action 3 開始」を押す。カメラの電源が入っていてPiのBLE範囲内にある必要がある。

## セキュリティ上の注意

- 閲覧ページと制御APIには認証がない。LAN内の人は誰でもカメラを開始／停止できる。LANの外には公開しないこと
- Wi-FiパスワードはPi上に平文ファイル（権限600）で置かれる
- RTMP受信ポート（1935）はLAN内だけに開け、投稿先パスも `action3` に限定すること。無制限に開けると第三者に配信を差し込まれる
- osmo-liveは非公式ツール。カメラのファームウェア更新で動かなくなる可能性がある。公式の開始方法はDJI Mimo経由

## 既知の制限

- 遅延6〜7秒（HLS方式）。低遅延が必要ならWebRTC化が必要
- 開始／停止の成否はRTMP接続の有無で判定している。カメラが範囲外・電源OFFの場合はタイムアウトして失敗表示になる
- 停止コマンド送信前に12秒待つ固定タイミング（ペアリング完了待ち）

## ライセンス

MIT License。詳細は [LICENSE](LICENSE) を参照。
