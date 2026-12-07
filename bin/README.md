# Prebuilt programs

Built from the source at commit `7eb52fc` (2026-12-04), whose files match the merge of pull request #2.
These are snapshots and do not update when the code changes. To get current programs, build from source.

| Folder | For |
| --- | --- |
| `mac-arm64/` | Apple silicon Macs |
| `dgx-spark-linux-arm64/` | DGX Spark (Ubuntu 24.04, ARM64); needs `libsqlite3-0` |

Run from inside the folder, because the programs read `mission.cfg` and the tests run `./build/craft`:

```bash
cd bin/dgx-spark-linux-arm64
./craft
./craft_tests
```

Running them creates `telemetry.db` there, which git ignores.
