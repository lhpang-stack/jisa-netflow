"""Assemble only TeX sources, bibliographic inputs and the figures actually referenced by the paper."""
import argparse
import hashlib
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def files(root):
    collected=set()
    def add(path):
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError(f"Missing or invalid TeX input: {path}")
        relative=path.relative_to(root).as_posix()
        if relative in collected:return
        collected.add(relative)
        if path.suffix!=".tex":return
        s=path.read_text()
        for inc in re.findall(r"\\input\{([^}]+)\}",s):
            child=root/inc
            add(child if child.suffix else child.with_suffix(".tex"))
        for inc in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}",s):add(root/inc)
        for inc in re.findall(r"\\bibliography\{([^}]+)\}",s):add(root/(inc+".bib"))
    add(root/"main.tex")
    return sorted(collected)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ["source","output","bbl"]:parser.add_argument(k,type=Path)
    a=parser.parse_args()
    root=a.source.resolve()
    if not a.bbl.is_file():raise FileNotFoundError(a.bbl)
    items=files(root)
    with ZipFile(a.output,"w",compression=ZIP_DEFLATED) as z:
        for item in items:z.write(root/item,item)
        z.write(a.bbl,"main.bbl")
    with ZipFile(a.output) as z:
        if z.testzip() or set(z.namelist())!={*items,"main.bbl"}:raise ValueError("Invalid upload archive")
        for item in items:
            if hashlib.sha256(z.read(item)).digest()!=hashlib.sha256((root/item).read_bytes()).digest():raise ValueError(item)
    print("Verified TeX source members:",len(items)+1)
