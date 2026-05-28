# UAV RF Payload — Architecture

## Goals

A passive RF data-collection payload that flies on a UAV, captures spectrum and
avionics-bus traffic, and hands the full dataset to a ground station for offline
analysis and report generation.

- **Passive** by design: every avionics tap is RX-only and never drives the
  source line.
- **Fire-and-forget** mission execution: the GCS uploads `mission.yaml` before
  takeoff; the airborne side executes it autonomously and writes everything to
  a local NVMe SSD. No live control link is required during flight.
- **GCS-side analysis**: post-flight, the GCS pulls the session directory off
  the SSD and produces an HTML report.

## High-level block diagram

```mermaid
flowchart LR
    subgraph Aircraft
        subgraph RFSense [RF Sense Front End]
            ANT1[Log-detector antenna]
            ANT2[SDR antenna]
            LOG[AD8317 log detector]
            ADC[ADS1115 16-bit I2C ADC]
            SDR[HackRF / RTL-SDR v4]
        end

        subgraph Avionics [Existing Avionics]
            FC[Flight Controller]
            C2[C2 / Telemetry Receiver]
            GPS[GPS Module + PPS]
        end

        subgraph Payload [Payload Computer]
            PI[Pi 5 8GB + NVMe SSD]
        end

        ANT1 --> LOG --> ADC
        ANT2 --> SDR
        ADC -- I2C1 --> PI
        SDR -- USB 3 --> PI

        FC  -. RX-only tap .-> PI
        C2  -. RX-only tap .-> PI
        GPS -. RX-only tap .-> PI
        GPS -- PPS --> PI
    end

    subgraph Ground [Ground Station]
        PLAN[Mission planner]
        MISSION[(mission.yaml)]
        INGEST[Post-flight ingester]
        REPORT[HTML report]
    end

    PLAN --> MISSION
    MISSION -. SSH/USB preflight .-> PI
    PI -. SSH rsync post-flight .-> INGEST
    INGEST --> REPORT
```

## Components

### Airborne

| Subsystem        | Part                                    | Notes                                                                 |
|------------------|-----------------------------------------|-----------------------------------------------------------------------|
| Compute          | Raspberry Pi 5, 8 GB                    | USB-C PD 5 V / 5 A. Disable HDMI/Wi-Fi power saving in flight.        |
| Storage          | NVMe M.2 2230/2242 on Pi 5 PCIe HAT     | 256 GB+. I/Q at 8 Msps complex int8 ≈ 16 MB/s.                        |
| Broadband RSSI   | AD8317 eval board + ADS1115             | 1 MHz – 10 GHz, ~50 dB log-linear range. ADS1115 over I²C.            |
| SDR              | HackRF One *(or RTL-SDR v4)*            | HackRF: 1 MHz – 6 GHz, 20 Msps. RTL-SDR: 24–1766 MHz, 2.4 Msps.        |
| Avionics taps    | 3× passive UART taps                    | Series 1 kΩ + level shifter where source is 5 V (see `wiring.md`).    |
| Time reference   | GPS PPS → GPIO 18                       | `pps-gpio` overlay + `chrony` for sub-µs alignment between streams.   |
| Status           | 3 GPIO LEDs (boot, capture, fault)      | Optional 128×32 OLED on I²C for preflight self-test display.          |

### Ground

| Subsystem       | Form                              |
|-----------------|-----------------------------------|
| Mission planner | YAML editor + `mission-validate`  |
| Uploader        | `scp mission.yaml pi@payload:/boot/firmware/mission.yaml` |
| Ingester        | `payload-pull <session-id>` (rsync over SSH) |
| Report          | Jinja2 → HTML, embedded plots (matplotlib + plotly), I/Q kept as SigMF |

## Data flow

1. **Boot.** `payloadd.service` (systemd) starts, reads `mission.yaml`, allocates
   a session directory `/data/captures/<mission_id>/`, and spawns one async task
   per enabled service.
2. **Capture, in parallel.**
   - `uart_tap` writes every byte from each tap UART as length-framed records
     with monotonic + GPS timestamps to `taps/<name>.bin`.
   - `rf_power` samples the AD8317 via ADS1115 at 50 Hz, converts mV → dBm
     using the calibrated slope/intercept, and writes `rf_power.parquet`.
   - `sdr_capture` walks the mission's SDR plan: I/Q captures land in
     `sdr/<step>.sigmf-data` with paired `.sigmf-meta` files; sweeps land in
     `sdr/<step>.sweep.parquet`.
3. **Manifest.** A `manifest.json` is updated on flush so a partial capture is
   still usable after an abrupt power loss.
4. **Land.** Operator pulls the session directory; report generator decodes the
   tap streams (MAVLink/CRSF/NMEA), aligns them against the RF power trace,
   overlays SDR detections on the flight track, and writes
   `reports/<mission_id>.html`.

## Time alignment

All on-aircraft timestamps are taken from `clock.now()` which returns a
`(monotonic_ns, gps_utc_ns_or_none)` pair. Monotonic is the source of truth for
ordering; GPS UTC (disciplined by PPS via `chronyd`) is the source of truth for
absolute time. The ingester rebuilds an absolute timeline using whichever
GPS lock window is longest.

## Protocols

The tap parsers are protocol-agnostic at the wire layer — `uart_tap` just frames
raw bytes. Decoders are applied post-flight (on the GCS) so the airborne side
never blocks on a malformed frame:

- `mavlink` — MAVLink 1/2 over the FC↔C2 telemetry link, decoded with `pymavlink`.
- `crsf` — Crossfire / ELRS at 420 kbaud, decoded with a small in-tree parser.
- `nmea_ubx` — GPS NMEA-0183 sentences and UBX binary frames interleaved.

## Mission file

Mission upload format is documented in `mission-protocol.md`. The airborne side
treats the file as the *only* configuration source — there is no live override
path, intentionally.

## Operator notes

- Confirm that passive RF capture in the bands you intend to record is permitted
  by local regulation. This payload only **receives**; it does not transmit on
  the SDR channel. The HackRF is configured RX-only in `sdr_capture`.
- Tap wires must be RX-only on the Pi side. Verify with a meter before every
  flight — a Pi UART accidentally driving an FC TX line will brick avionics.
- NVMe write endurance: at sustained 16 MB/s, a 256 GB consumer SSD with 600 TBW
  rating tolerates ~10 000 hours of continuous I/Q logging. Not a concern at
  sortie scale.
