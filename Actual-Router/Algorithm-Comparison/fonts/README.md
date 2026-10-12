# Fonts for the Bengali LaTeX report

The report uses `ThesisBangla-Regular.ttf` and `ThesisBangla-Bold.ttf`. These are mixed-script derivatives of **Noto Sans Bengali** and **Noto Sans**, merged with FontTools so Bengali prose and English technical labels work within the same XeLaTeX text runs. The family and PostScript names were changed to **Thesis Bangla** / **ThesisBangla** for the derivative.

The fonts remain under the **SIL Open Font License 1.1**. See `LICENSE.txt`. Original copyright/license name records are retained. This is a project font bundle, not an official new release of Noto.

Original upstream files:

- https://github.com/notofonts/noto-fonts/tree/main/hinted/ttf/NotoSansBengali
- https://github.com/notofonts/noto-fonts/tree/main/hinted/ttf/NotoSans
- License: https://github.com/notofonts/noto-fonts/blob/main/LICENSE

Keep the two `ThesisBangla` font files beside the license in `fonts/` next to the Bengali `.tex` file. The original four Noto files are retained locally for rebuilding the derivatives, but are not required for compiling the supplied report.
