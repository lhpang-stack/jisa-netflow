"""Compare self-contained manuscript sources and compile the marked PDF for author inspection."""
import argparse
import re
from pathlib import Path
import shutil
import subprocess

INPUT = re.compile(r"\\input\{([^}]+)\}")
GRAPHIC = re.compile(r"(\\includegraphics(?:\[[^\]]*\])?\{)([^}]+)\}")


def flatten(path, root, figures, prefix):
    text = path.read_text()
    def graphic(match):
        relative=Path(match[2])
        source=root/relative
        if not source.is_file() or not source.resolve().is_relative_to(root):
            raise ValueError(f"Missing or invalid graphic {source}")
        dest=figures/prefix/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,dest)
        return match[1]+(Path(prefix)/relative).as_posix()+"}"
    text=GRAPHIC.sub(graphic,text)
    def include(match):
        item=root/match[1]
        if not item.suffix: item=item.with_suffix(".tex")
        return flatten(item, root, figures, prefix)
    return INPUT.sub(include,text)


def build(old,new,work):
    work.mkdir(parents=True,exist_ok=True)
    for tag,folder in [("previous",old),("revised",new)]:
        (work/f"{tag}.tex").write_text(flatten(folder/"main.tex",folder,work,tag))
    shutil.copyfile(old/"references.bib",work/"references.bib")
    subprocess.run(["latexmk","-pdf","-interaction=nonstopmode","-halt-on-error","previous.tex"],cwd=work,check=True)
    previous=work/"previous.tex"
    old_text=previous.read_text()
    revised_text=(work/"revised.tex").read_text()
    new_labels=set(re.findall(r"\\label\{([^}]+)\}",revised_text))
    numbers=dict(re.findall(r"\\newlabel\{([^}]+)\}\{\{([^}]+)\}",(work/"previous.aux").read_text()))
    # A deleted figure's number in deleted prose refers to the submitted manuscript.
    def original_ref(match):
        label=match[1]
        return match[0] if label in new_labels or label not in numbers else numbers[label]
    previous.write_text(re.sub(r"\\ref\{([^}]+)\}",original_ref,old_text))
    with (work/"marked.tex").open("w") as out:
        subprocess.run(["latexdiff","--type=CFONT","--graphics-markup=0",
                        "previous.tex","revised.tex"],cwd=work,stdout=out,check=True)
    marked=work/"marked.tex"
    text=marked.read_text()
    # latexdiff can color booktabs trimming and column ranges as if they were prose.
    text=re.sub(r"\\cmidrule\\DIFaddFL\{(\([lr]+\))\}\{\\DIFaddFL\{(\d+-\d+)\}\}",
                lambda m:r"\cmidrule"+m[1]+"{"+m[2]+"}",text)
    marked.write_text(text)
    shutil.copyfile(new/"references.bib",work/"references.bib")
    subprocess.run(["latexmk","-pdf","-interaction=nonstopmode","-halt-on-error","marked.tex"],cwd=work,check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["old","new","work"]:p.add_argument(k,type=Path)
    a=p.parse_args()
    build(a.old.resolve(),a.new.resolve(),a.work.resolve())
