# Compatibility

Each style's official LaTeX sample is converted to RASH and printed two ways: **LaTeX**, our `.tex` compiled with the venue's own class, and **CSS**, the style's stylesheet printed by Chromium (what Writ shows).
Both are compared with the **official** PDF, the sample compiled by the venue's class. Each cell reads LaTeX / CSS. From `make eval`; every column is in the style's README.

- **Builds**: the output compiled. **Pages**, **Undefined refs**, **Formulas** (math that reaches the output): official / LaTeX / CSS.
- **Style score**: share of page checks that match the official PDF (page size, fonts, margins, leading, header/footer, title); **Failed checks** names the others.
- **Text box IoU**: overlap of the text area on each page with the official one (1 = same place). **WER**: word error rate, words that differ (0 = same text). **SSIM**: page image similarity (1 = identical).
- **Papers**: the RASH papers of this repo (`tests/sample.html`, `data/rash/`) that compile with the style, out of those tested; the badges show the same number.

**\*** marks a value to correct. Thresholds: Builds yes; Pages = official; Undefined refs 0; Formulas = official; Style score 1 (every check); Text box IoU >= 0.9; WER <= 0.05; SSIM >= 0.7; Papers all of them.

| Style | Papers | Builds | Pages | Undefined refs | Formulas | Style score | Failed checks | Text box IoU | WER | SSIM |
|---|---|---|---|---|---|---|---|---|---|---|
| acm-icps | 3/5* | no official sample yet | | | | | | | | |
| acm-journal-large | 0/5* | no official sample yet | | | | | | | | |
| arxiv | 5/5 | yes / yes | 3 / 3 / 3 | 0 / 0 / 0 | 5 / 5 / 5 | 1 / 1 | none / none | 0.938 / 0.952 | 0 / 0.0148 | 0.803 / 0.693* |
| cambridge | 0/5*, class not here | no official sample yet | | | | | | | | |
| ceur | 0/5*, class not here | yes / yes | 9 / 9 / 9 | 0 / 0 / 0 | - / - / - | 0.83* / 0.83* | fonts / fonts | 0.931 / 0.954 | 0.214* / 0.169* | 0.672* / 0.706 |
| oup | 0/5* | yes / yes | 10 / 7* / 10 | 0 / 0 / 0 | - / - / - | 0.67* / 0.67* | fonts, header_footer / fonts, header_footer | 0.656* / 0.872* | 0.47* / 0.697* | 0.294* / 0.431* |
| peerj | 3/5* | no official sample yet | | | | | | | | |
| rash | 5/5 | no official sample yet | | | | | | | | |
| springer-lncs | 3/5* | no official sample yet | | | | | | | | |
