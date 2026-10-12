# বাংলা CSI acquisition report

এই সংশোধিত report-এর লক্ষ্য **ESP32 দিয়ে CSI সংগ্রহ করে CSV file-এ রাখা**।

- ৭ পৃষ্ঠা; ৮টি editable TikZ diagram।
- Espressif example-এর boot, connection, ping/reply, training ও channel estimation, LLTF settings, callback, serial output এবং Python-to-CSV flow বিস্তারিত।
- Origin, Cognitive Systems ও Aerial-এর basic overview এবং বর্তমান acquisition কাজের জন্য comparison।

Overleaf-এ `WiFi_Sensing_Bangla_Overleaf.zip` দিয়ে **New Project > Upload Project** করুন।

1. Main document: `WiFi_Sensing_Algorithm_Comparison_Bangla.tex`
2. Compiler: **XeLaTeX**
3. `fonts/` folder একই জায়গায় রাখুন।
4. Recompile করুন।

Diagram পরিবর্তনের জন্য `.tex`-এর `tikzpicture` block এবং `flowthree` call edit করুন। আলাদা image file দরকার নেই। Supplied mixed-script fonts-এর license ও provenance `fonts/` folder-এ আছে।

Commercial diagram public description-এর high-level flow; exact private algorithm নয়। Aerial cloud diagram নির্দিষ্ট 2019 pilot-এর জন্য। Recommendation বর্তমান raw CSI ও CSV সংগ্রহের জন্য; human-detection accuracy ranking নয়।

Local XeLaTeX থাকলে source directory থেকে দুবার চালান:

```powershell
xelatex -interaction=nonstopmode -halt-on-error WiFi_Sensing_Algorithm_Comparison_Bangla.tex
```
