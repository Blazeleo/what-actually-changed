#!/bin/bash
# Render the capstone markdown deliverables to PDF, into pdf/.
#
# Run from the repository root:   bash app/scripts/build_pdfs.sh
#
# pandoc -> xelatex, not pandoc -> HTML -> Chrome: Chrome's headless
# --print-to-pdf hangs indefinitely on any page containing a local image,
# whether the image is referenced by path or inlined as a data URI.
#
# Font is Arial Unicode MS because the documents use → (48 times), §, … and ②,
# none of which exist in Helvetica Neue; xelatex drops missing glyphs silently
# rather than failing, so a prettier font would quietly lose the arrows.
set -euo pipefail

export PATH="/Library/TeX/texbin:$PATH"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
mkdir -p pdf

HEADER="$(mktemp -t pdfheader).tex"
cat > "$HEADER" <<'TEX'
% Scale every screenshot to the text width and cap its height, so a tall
% capture never runs past the bottom of a page.
\usepackage{graphicx}
\setkeys{Gin}{width=\linewidth,height=0.82\textheight,keepaspectratio}

% The comparison tables are three columns of long prose. Shrink them so the
% columns keep their proportions instead of overflowing the margin.
\usepackage{array}
\let\oldlongtable\longtable
\def\longtable{\footnotesize\oldlongtable}
TEX

DOCS=(README 2-problem-framing 3-demo-script 4-prompt-comparison
      5-evaluation-report 6-engineering-justification)

for f in "${DOCS[@]}"; do
  pandoc "$f.md" \
    --from gfm --to pdf --pdf-engine=xelatex \
    -V geometry:a4paper -V geometry:margin=2cm \
    -V mainfont="Arial Unicode MS" -V monofont="Menlo" -V fontsize=10pt \
    -V colorlinks=true -V linkcolor=NavyBlue \
    -H "$HEADER" \
    -o "pdf/$f.pdf"
  printf '  %-34s %s pages\n' "$f.pdf" "$(pdfinfo "pdf/$f.pdf" | awk '/^Pages/{print $2}')"
done

rm -f "$HEADER"
