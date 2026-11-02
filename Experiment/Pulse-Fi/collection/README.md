# Collection

Firmware/collector 0.4.0 supports `CSI_V1` and epoch-aware `CSI_V2`, bounded line
assembly, optional `--tx-port COM4` diagnostics, and a fail-closed provisional
`--require-quality` gate. `run_trial.py` requires the gate before the BPM prompt
and named export. See the [upgrade/validation guide](../docs/FIRMWARE_0_4_0.md).

For five seated and five empty-link one-minute recordings at 82.5 cm, use
[`run_trial.py` and the ten-trial guide](../docs/COLLECT_10_TRIALS.md).

নিজস্ব `capture.py`, `protocol.py` এবং parser/capture tests লেখা হয়েছে। Versioned RX serial -> raw CSV, exact serial log, session metadata, device counters ও timing/quality summary।

CLI usage ও setup: [run guide](../docs/RUN_EXPERIMENT_BN.md)। `configs/*.json` design reference; current collector সরাসরি CLI flags নেয়, JSON file load করে না। `session.example.json` metadata checklist; measured optional geometry/clock fields `--notes` বা session metadata-তে লিখতে হবে।

প্রথম milestone reference sensor ছাড়াই unlabeled collection। Fake বা inferred BPM raw label হিসেবে যোগ হবে না।

Validation: `python -m unittest discover -s collection -p "test_*.py" -v`। Simulated serial tests real hardware packet delivery/CSI quality প্রমাণ করে না।
