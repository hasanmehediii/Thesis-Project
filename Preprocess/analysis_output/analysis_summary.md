# ESP32 CSI recording analysis — findings

- **Data coverage:** Empty room: 290 samples over 61.300 s
  (4.71 saved samples/s). One person: 301 samples over
  61.801 s (4.85 saved samples/s).
- **Label correction:** Both CSVs contain the collection label `empty`. The person-file
  condition is assigned from `one_person_in_room.csv`, following the stated experiment.
- **CSI validation:** Raw bytes reproduce the stored magnitudes within rounding tolerance.
  117 of 128 original coefficient-pair positions are retained by the shared mask.
- **Signal strength:** Mean RSSI is -56.47 dBm (empty) and
  -59.95 dBm (person), a change of -3.48 dB.
- **CSI level:** The common-mask mean is 32.44 a.u. (empty) and
  30.71 a.u. (person), a change of -1.73 a.u.
  (-5.3% relative to the empty recording).
- **Local variability:** Mean coefficient temporal SD across accepted 5-second windows is
  4.07 a.u. (empty) and 3.28 a.u. (person),
  a change of -0.79 a.u. Human presence should not be assumed to always increase variability.
- **Evidence limit:** These are differences between two recordings, with one recording per
  condition. Occupancy is confounded with recording session. No generalization accuracy,
  person-count estimate, motion label, or causal effect is established.

**Presentation conclusion:** The two recordings have different measured signal levels and
CSI characteristics. This supports further controlled data collection to test occupancy
detection; it does not yet establish a reliable human detector.
