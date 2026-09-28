# CSI analysis summary

This report was generated from the two recordings in /home/biplob/Documents/Thesis-Project/Experiment/Code/csi_recordings:
- empty_room.csv
- one_person_in_room.csv

Key observations:
- RSSI is the clearest signal for presence changes and shows a larger spread in the person-present recording.
- Subcarrier amplitude traces show a shared jitter baseline, but the strongest structured events are dip-like artifacts that recur in the empty-room capture.
- The per-subcarrier variance profile confirms the variance is confounded by periodic dips, so amplitude variance should not be trusted without removing this artifact first.

Generated figures:
- chart_rssi_timeseries.png
- chart_rssi_bars.png
- chart_subcarrier_timeseries.png
- subcarrier_timeseries.png
- chart_subcarrier_variance.png
- chart_composite_dips_empty.png
- chart_composite_dips_person.png
