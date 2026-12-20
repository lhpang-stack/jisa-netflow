"""Render the historical supplement with explicit section breaks and Unicode math support."""
import argparse
from pathlib import Path
import subprocess
import tempfile

p=argparse.ArgumentParser()
p.add_argument("output",type=Path)
a=p.parse_args()
source=Path(__file__).with_name("historical_supplement.md")
text=source.read_text()+"\n\n"+source.with_name("comparison-tables.md").read_text()
for heading in ["## S2.", "## S6.", "## S7."]:
    text=text.replace(heading,"\\newpage\n\n"+heading)
a.output.parent.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    md=Path(tmp)/"supplement.md"
    md.write_text(text)
    head=Path(tmp)/"header.tex"
    head.write_text(r"""\usepackage{newunicodechar}
\newunicodechar{≥}{\ensuremath{\geq}}
\newunicodechar{≤}{\ensuremath{\leq}}
\setlength{\tabcolsep}{3pt}
""")
    subprocess.run(["pandoc",str(md),"-o",str(a.output),"--pdf-engine=xelatex","-H",str(head),"-V",
                    "geometry:top=0.58in,bottom=0.75in,left=0.72in,right=0.72in",
                    "-V","mainfont=STIX Two Text","-V","monofont=Menlo","-V","fontsize=10pt","-V","papersize=a4"],check=True)
