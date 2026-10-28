# Collection

নিজস্ব `capture.py`, `protocol.py` এবং parser/capture tests লেখা হয়েছে। Versioned RX serial -> raw CSV, exact serial log, session metadata, device counters ও timing/quality summary।

CLI usage ও setup: [run guide](../docs/RUN_EXPERIMENT_BN.md)। `configs/*.json` design reference; current collector সরাসরি CLI flags নেয়, JSON file load করে না। `session.example.json` metadata checklist; measured optional geometry/clock fields `--notes` বা session metadata-তে লিখতে হবে।

প্রথম milestone reference sensor ছাড়াই unlabeled collection। Fake বা inferred BPM raw label হিসেবে যোগ হবে না।

Validation: `python -m unittest discover -s collection -p "test_*.py" -v`। Simulated serial tests real hardware packet delivery/CSI quality প্রমাণ করে না।
