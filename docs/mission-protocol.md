# Mission Protocol v1

The GCS configures the payload exclusively through a YAML file delivered
**before takeoff**. There is no live control channel.

## Lifecycle

1. **Author** — operator writes / edits `mission.yaml` on the GCS.
2. **Validate** — `payload-mission validate mission.yaml` runs the same schema
   check the airborne side will run, plus a few sanity checks (enough free
   space for the planned I/Q budget, no overlapping SDR plan steps, etc.).
3. **Upload** — `scp mission.yaml pi@payload.local:/boot/firmware/mission.yaml`.
   Atomic move: written to `mission.yaml.new`, then renamed.
4. **Boot / arm** — `payloadd.service` reads the file once at start. The file
   is *not* re-read mid-flight.
5. **Execute** — services are spawned per the file and write into
   `/data/captures/<mission.id>/`.
6. **Ingest** — `payload-pull <mission.id>` rsyncs the session directory to the
   GCS after landing.

## Wire format

YAML 1.2. UTF-8. The top-level schema is versioned by `schema_version`. A
payload running protocol v1 rejects any other value.

## Field reference

| Path                              | Required | Type                | Notes |
|-----------------------------------|----------|---------------------|-------|
| `schema_version`                  | yes      | int                 | Must be `1`. |
| `mission.id`                      | yes      | str (slug)          | Becomes the session directory name. Must be filesystem-safe. |
| `mission.notes`                   | no       | str                 | Free-form. Copied into `manifest.json`. |
| `storage.base_dir`                | yes      | str (abs path)      | Parent directory for sessions. |
| `storage.min_free_gb`             | yes      | int                 | Refuse to start if free space below this. |
| `uart_taps[]`                     | no       | list of tap configs | Zero or more passive UART taps. |
| `uart_taps[].name`                | yes      | str (slug)          | Used as the output filename. |
| `uart_taps[].device`              | yes      | str                 | `/dev/ttyAMA{2,3,4}` per `wiring.md`. |
| `uart_taps[].baud`                | yes      | int                 | One of `{9600, 38400, 57600, 115200, 230400, 420000, 921600}`. |
| `uart_taps[].protocol`            | yes      | enum                | `mavlink` \| `crsf` \| `nmea_ubx` \| `raw`. Hint only — used by GCS decoder. |
| `uart_taps[].description`         | no       | str                 | Human note. |
| `rf_power.enabled`                | yes      | bool                | |
| `rf_power.device`                 | yes      | enum                | `ads1115` is the only supported value in v1. |
| `rf_power.i2c_bus`                | yes      | int                 | Typically `1`. |
| `rf_power.i2c_addr`               | yes      | int                 | `0x48`–`0x4B`. |
| `rf_power.channel`                | yes      | int                 | `0`–`3`. |
| `rf_power.sample_hz`              | yes      | int                 | `1`–`860`. |
| `rf_power.detector.model`         | yes      | str                 | Free-form (e.g. `"AD8317"`). |
| `rf_power.detector.slope_mv_per_db` | yes    | float               | From bench calibration. |
| `rf_power.detector.intercept_dbm` | yes      | float               | From bench calibration. |
| `sdr.enabled`                     | yes      | bool                | |
| `sdr.driver`                      | yes      | enum                | `hackrf` \| `rtlsdr` \| `airspy`. |
| `sdr.plan[]`                      | yes      | list of plan steps  | Executed in order. |
| `sdr.plan[].mode`                 | yes      | enum                | `iq_capture` \| `sweep`. |
| (mode-specific)                   |          |                     | See `payload/airborne/payloadd/config.py` for full field list. |
| `time_sync.pps_gpio`              | yes      | int                 | GPIO number, must match `pps-gpio` overlay. |
| `time_sync.prefer_gps_time`       | yes      | bool                | If true, manifest absolute times use GPS UTC; else system clock at boot. |

## On-disk session layout

After execution the session directory contains:

```
<base_dir>/<mission.id>/
├── manifest.json              # written incrementally
├── mission.yaml               # copy of the mission file as executed
├── taps/
│   ├── fc_to_c2.bin           # framed records, see frame layout below
│   ├── c2_to_fc.bin
│   └── gps.bin
├── rf_power.parquet           # columns: t_mono_ns, t_gps_ns, mv, dbm
└── sdr/
    ├── 000.iq.sigmf-data
    ├── 000.iq.sigmf-meta
    └── 001.sweep.parquet
```

### Tap frame layout

Each record in a `taps/*.bin` file is:

```
+--------+--------+----------------+----------------+-----+---------+
| u8 ver | u8 src | u64 t_mono_ns  | u64 t_gps_ns   | u16 | payload |
| = 0x01 | = code | LE             | LE (0 if no fix)| len |  bytes  |
+--------+--------+----------------+----------------+-----+---------+
```

`src` codes are assigned by `uart_tap.SourceCode` and pinned in
`mission.yaml`'s tap order so the GCS can reconstruct provenance from `manifest.json`.

## Backwards compatibility

The payload rejects unknown top-level keys to surface typos. To add a field,
bump `schema_version` and version both the airborne config loader and the GCS
validator in lockstep.
