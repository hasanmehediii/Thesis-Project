# Preprocessing

Planned pipeline: layout-aware signed-byte decode -> fixed validity mask -> amplitude -> timing segmentation/resampling -> DC removal -> band-pass -> smoothing -> edge rejection -> windows -> normalization।

একই session ও fixed layout-এর বাইরে filter state যাবে না। Long gap বা reboot পেরিয়ে interpolation/window তৈরি হবে না। Output array-এর সঙ্গে timestamps, bin IDs, quality mask এবং configuration hash থাকবে। Numerical choices ও pseudocode: [architecture](../docs/ARCHITECTURE_BN.md)। এখন processing code নেই।
