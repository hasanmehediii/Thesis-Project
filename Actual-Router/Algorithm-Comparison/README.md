# Wi-Fi sensing algorithm comparison

English and Bengali LaTeX reports comparing Espressif with Origin Wireless, Cognitive Systems and Aerial Technologies. The updated Bengali report focuses on **collecting CSI and saving CSV files**: seven pages with eight editable flow diagrams. Evidence reviewed on **12 October 2026**.

## Files

- `WiFi_Sensing_Algorithm_Comparison.tex`: self-contained editable LaTeX source, including references.
- `WiFi_Sensing_Algorithm_Comparison.pdf`: compiled reading copy.
- `WiFi_Sensing_Algorithm_Comparison_Bangla.tex`: Bengali source explaining the Espressif acquisition mechanism in detail, three short company overviews, and a comparison for the current CSI-to-CSV task.
- `WiFi_Sensing_Algorithm_Comparison_Bangla.pdf`: compiled Bengali reading copy.
- `WiFi_Sensing_Bangla_Overleaf.zip`: Bengali source and bundled open-source fonts for uploading to Overleaf.

The Bengali report explains boot initialization, station connection, gateway ping, router reply, training-based channel estimation, LLTF configuration, the CSI callback, buffer format, serial output, Python parsing and CSV writing. Origin, Cognitive Systems and Aerial are brief architectural references. Detector design, classifier training, sensing FSMs and the evaluation plan have been removed from the Bengali version. The English report retains its earlier, broader sensing scope.

## Compile the English version

Upload the `.tex` file to Overleaf as the main document and choose **pdfLaTeX**. No additional figures or bibliography files are required.

With a local TeX installation, run twice from this directory:

```powershell
pdflatex -interaction=nonstopmode -halt-on-error WiFi_Sensing_Algorithm_Comparison.tex
pdflatex -interaction=nonstopmode -halt-on-error WiFi_Sensing_Algorithm_Comparison.tex
```

Alternatively:

```powershell
tectonic WiFi_Sensing_Algorithm_Comparison.tex
```

The vendor summaries describe published mechanisms, not reverse-engineered proprietary code. `ND` means the reviewed sources do not disclose the detail. No shared-dataset accuracy ranking or vendor pricing estimate is presented. The recommended starting point is based on the existing hardware and research reproducibility.

## Compile the Bangla version

For the Bengali report, upload `WiFi_Sensing_Bangla_Overleaf.zip` as a new Overleaf project. Set the main document to `WiFi_Sensing_Algorithm_Comparison_Bangla.tex` and select **XeLaTeX**. Use **pdfLaTeX** only for the English version.

The `fonts/` folder must remain next to the Bengali `.tex` file. It contains `ThesisBangla-Regular.ttf` and `ThesisBangla-Bold.ttf`, open-source mixed Bengali/Latin derivatives made from Noto Sans Bengali and Noto Sans. The font license and provenance are included. All eight diagrams are native TikZ code, so no separate images or external figure files are needed.

Local build (run twice):

```powershell
xelatex -interaction=nonstopmode -halt-on-error WiFi_Sensing_Algorithm_Comparison_Bangla.tex
xelatex -interaction=nonstopmode -halt-on-error WiFi_Sensing_Algorithm_Comparison_Bangla.tex
```

The commercial diagrams show publicly described processing roles, not verified proprietary control flow. The Aerial cloud diagram is explicitly scoped to the historical 2019 pilot. The Bengali recommendation concerns raw CSI acquisition and CSV storage with the existing ESP32/router, not detection accuracy.

## Local source provenance

ESP-CSI commit: `8633d67152db2808f141cc1595970aa9cf406045`.

SHA-256 of the inspected firmware `app_main.c`:

```text
4ACC787DDAF2C5C1A9A22BB8E4820FEE87F31165B2A03D417FCFFDD62A83AE92
```

SHA-256 of the inspected `collect_csi.py`:

```text
2AF2C2479FA29292BB5ECFD1547F5E26A50490F1CDE24440B6361CF252095E28
```
