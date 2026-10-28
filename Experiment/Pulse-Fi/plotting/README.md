# Plotting

`plot_raw.py` এখন raw coefficient amplitude, RSSI এবং selected-profile interarrival histogram তৈরি করে। Usage [run guide](../docs/RUN_EXPERIMENT_BN.md)-এ। Most common এক boot/length/mode/bandwidth/channel profile নেয়; available থাকলে data frames নেয়। Invalid প্রথম coefficient ও বড় gap পেরিয়ে trace জোড়া দেয় না। এটি unfiltered preview; full quality audit নয়।

Heatmap, before/after filtering, spectrum এবং independent-reference comparison পরে যোগ হবে। Physiological estimate বা measured research result এখন নেই।
