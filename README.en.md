# osmo-action-ble-rtmp

[日本語](README.md) | English

Start and stop a DJI Osmo Action live stream from a Raspberry Pi over BLE — no DJI Mimo app needed — and watch it in a browser on your LAN.

Tested with an Osmo Action 3. The underlying BLE tool claims support for Action 3/4/5 Pro/6 and Pocket 3, but those are untested here.

```
[Start button on viewing page]
        |
Raspberry Pi (proxy.py) --BLE--> Osmo Action 3
        ^                            |
        | RTMP (1935)                | Wi-Fi
   MediaMTX --HLS--> proxy.py (8080) --> Browser
```

- **Start**: the Pi tells the camera over BLE to join Wi-Fi and stream to an RTMP URL. Once the stream is up, the control tool can exit — the camera keeps streaming on its own.
- **Stop**: a stop command is sent from a fresh BLE session.
- **Video**: MediaMTX receives RTMP and remuxes it to HLS (no transcoding). Latency is about 6–7 seconds.
- **Measured** (2026-12-26, Raspberry Pi 3 / Debian 13 arm64): 1280x720/30fps, ~4.2 Mbps, H.264+AAC. About 25 s from pressing start to streaming, about 15 s to stop.

## Components

| File | What it is |
|---|---|
| `proxy.py` | Viewing page (Pi camera / ATOM Cam / Action 3 switcher plus start/stop buttons) and control API (`/action3ctl/status|start|stop`). Also proxies MediaMTX HLS (127.0.0.1:8888). |
| `start-manual.sh` | Start streaming manually from the shell, without the page. |
| `mediamtx-action3.example.yml` | Example MediaMTX config (RTMP ingest restricted to the `action3` path). |

BLE control itself is done by [KevinCowleys/osmo-live](https://github.com/KevinCowleys/osmo-live) (MIT), which is not included in this repository.

## Setup

### 1. Build osmo-live

You need Go. It builds on the Pi itself (a few minutes on a Pi 3).

```bash
mkdir -p ~/osmo-live-trial && cd ~/osmo-live-trial
git clone https://github.com/KevinCowleys/osmo-live.git src
cd src && go build -o ../osmo-live .
```

Check that BLE scanning works without sudo (it goes through BlueZ's D-Bus API, so a regular user usually works):

```bash
cd ~/osmo-live-trial
echo 0 | ./osmo-live -scan -ssid dummy -password dummy -rtmp rtmp://127.0.0.1:1935/action3
# OK if you see something like: [1] OsmoAction3-XXXXXX (RSSI: -48) AA:BB:CC:DD:EE:FF
```

### 2. Store the Wi-Fi credentials

Write the SSID and password of the Wi-Fi network the camera should join, SSID on line 1 and password on line 2. Keep them out of chats and repositories.

```bash
printf 'SSID: '; read SSID; printf 'Wi-Fi password: '; read -s PASS; echo
printf '%s\n%s\n' "$SSID" "$PASS" > ~/osmo-live-trial/wifi.txt
chmod 600 ~/osmo-live-trial/wifi.txt
```

### 3. MediaMTX

Using `mediamtx-action3.example.yml` as a reference, configure RTMP ingest, the `action3` path, and publish restrictions (publishing to `action3` from the LAN only; viewing via localhost only). Open port 1935 to your LAN only in the firewall. Do not port-forward it on your router.

### 4. Run proxy.py

```bash
RTMP_URL=rtmp://<Pi LAN IP>:1935/action3 \
OSMO_DEVICE=<camera BLE address> \
python3 proxy.py 8080
```

Environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `RTMP_URL` | `rtmp://192.168.1.10:1935/action3` | Stream destination told to the camera. Set it to the Pi's LAN IP. |
| `OSMO_DEVICE` | (empty) | Camera BLE address. Empty means the first device found. |
| `OSMO_DIR` | `~/osmo-live-trial` | Where the osmo-live binary and wifi.txt live. |
| `SERVE_DIR` | `~/serve` | Root directory for static files. |
| `OSMO_RES` / `OSMO_FPS` / `OSMO_BITRATE` | `720` / `30` / `4000` | Stream resolution, fps, and kbps. |

Open `http://<Pi LAN IP>:8080/mediamtx.html` in a browser and press "Action 3 開始" (Start). The camera must be powered on and within BLE range of the Pi.

## Security notes

- The viewing page and control API have **no authentication**. Anyone on your LAN can start and stop the camera. Do not expose them outside the LAN.
- The Wi-Fi password sits on the Pi as a plaintext file (mode 600).
- Open the RTMP ingest port (1935) to the LAN only and restrict publishing to the `action3` path. Left unrestricted, a third party could inject their own stream.
- osmo-live is an unofficial tool. A camera firmware update may break it. The official way to start a stream is through DJI Mimo.

## Known limitations

- 6–7 s latency (HLS). Use WebRTC if you need low latency.
- Start/stop success is judged by whether an RTMP connection exists. If the camera is out of range or powered off, it times out and shows a failure.
- Stopping waits a fixed 12 s before sending the stop command (waiting for pairing to complete).

## License

MIT License. See [LICENSE](LICENSE) for details.
