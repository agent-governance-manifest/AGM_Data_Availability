"""Check JSS Phase 2 gates for a LaTeX root file. Requires TeX Live/latexmk."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

WORK = Path(__file__).resolve().parents[1]
FINAL = WORK / "data/figure3_repository_level_source_data_v2_final.csv"
DIGEST = "d32848fcf8f4ebffdb077c5ab52bed2032139dbd711b38d70494d0706e23342f"
LABELS = (
    ("E",r"policy\s*(?:/|or|and)\s*disclosure|AI[- ]use polic(?:y|ies)(?:\s*(?:/|or|and)\s*disclosure)?"),
    ("F",r"contributor accountability(?:\s*(?:/|or|and)\s*confirmation)?|accountability(?: cues?)?"),
    ("G",r"(?:extra )?evidence obligations?"),
    ("H",r"(?:contribution )?risk classification"),
    ("I",r"maintainer(?:[- ]facing)? (?:review )?gat(?:e|es|ing)(?:\s*(?:/|or|and)\s*support)?"),
    ("J",r"machine[- ]readable(?:\s*(?:/|or|and)\s*workflow(?:[- ]enforced)?)?(?: AI governance)?"),
    ("K",r"any (?:localized |local )?(?:AI[- ])?governance cue|any local(?:ized)? cue"),
    ("L",r"(?:canonical )?project[- ]wide (?:governance |governability )?(?:arrangement|mechanism|manifest)s?"),
)


def strip_comments(text):
    return re.sub(r"(?m)(?<!\\)(?:\\\\)*%[^\n]*", "", text)


def expand(path, stack=(), base=None):
    path = path.resolve()
    if path in stack:
        raise ValueError(f"Recursive input: {path}")
    if base is None:
        base = path.parent
    text = strip_comments(path.read_text(encoding="utf-8-sig"))

    def replace(match):
        name = Path(match[1].strip())
        if not name.suffix:
            name = name.with_suffix(".tex")
        candidates = (base/name, path.parent/name)
        source = next((p for p in candidates if p.is_file()), None)
        if source is None:
            raise ValueError(f"Cannot read included file: {name}")
        return "\n" + expand(source, stack+(path,), base) + "\n"

    return re.sub(r"\\(?:input|include|subfile)\s*\{([^{}]+)\}", replace, text)


def environments(text, name):
    return re.findall(r"\\begin\s*\{"+re.escape(name)+r"\}(.*?)\\end\s*\{"+re.escape(name)+r"\}", text, flags=re.S)


def prose(text):
    text = re.sub(r"\\begin\{(lstlisting|verbatim\*?|minted)\}.*?\\end\{\1\}", "", text, flags=re.S)
    text = re.sub(r"\\(?:begin|end)\s*\{[^{}]*\}", "", text)
    text = re.sub(r"\\(?:[A-Za-z]*cite[A-Za-z]*|label|[A-Za-z]*ref|url|includegraphics|bibliography|"
                  r"bibliographystyle)\*?(?:\s*\[[^\]]*\])*\s*\{[^{}]*\}", "", text)
    text = re.sub(r"\\href\{[^{}]*\}", "", text)
    text = re.sub(r"(?<=\d)\{,\}(?=\d)|(?<=\d)\\[,; ](?=\d)", ",", text)
    text = re.sub(r"\\(?:textpercent|%)", "%", text)
    text = re.sub(r"\\(?:leq?|geq?|times|rightarrow)\b", " ", text)
    text = text.replace("\\\\", "\n").replace("&", " | ")
    text = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", "", text)
    text = re.sub(r"\\([_&#{}$])", r"\1", text)
    text = re.sub(r"[{}$]", "", text).replace("~"," ")
    return re.sub(r"[‐‑–—]","-",text)


def sentences(text):
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n\s*\n", text)


def expected_counts():
    if sha256(FINAL.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Final CSV SHA-256 does not match the JSS freeze")
    with FINAL.open(encoding="utf-8",newline="") as f:
        rows = list(csv.DictReader(f))
    names = list(rows[0])[1:9]
    if len(rows) != 50 or len({row["repository"] for row in rows}) != 50:
        raise ValueError("Final CSV does not contain 50 distinct repositories")
    return dict(zip("EFGHIJKL",(sum(int(r[name]) for r in rows) for name in names)))


def inconsistent_claims(text, counts):
    """Check explicit 50-repo claims with an identifiable measure or column."""
    def mismatch(label, value, percent):
        expected = counts[label] * (2 if percent else 1)
        if abs(float(value)-expected) > 0.00001:
            errors.append(f"{label}: {value}{'%' if percent else '/50'} vs expected {expected}")

    errors = []
    for sentence in sentences(text):
        for match in re.finditer(r"(?i)\b(?:Col(?:umn)?\.?\s+)?([E-L])\s*[:=]\s*(\d+(?:\.\d+)?)\s*(%|/\s*50\b)?",sentence):
            mismatch(match[1].upper(),match[2],match[3]=="%")
        for label, name in LABELS:
            # Local proximity limits cross-association of numbers in a sentence with several measures.
            number = r"(\d+(?:\.\d+)?)\s*(%|/\s*50\b|(?:out\s+)?of\s+50\b)"
            forward = rf"(?i)\b(?:{name})\b\s*(?:was|were|occurred in|appeared in|found in|in|at|:|=|\||\()?\s*{number}"
            reverse = rf"(?i){number}\s*(?:\(\s*\d+\s*/\s*50\s*\)\s*)?(?:(?:of )?(?:the )?(?:50 )?(?:audited )?repositories )?(?:had|have|showed|reported|with|of|for|\||\()\s+(?:{name})\b"
            for expression in (forward, reverse):
                for match in re.finditer(expression,sentence):
                    mismatch(label,match[1],match[2]=="%")
            table_row = rf"(?im)^\s*(?:{name})\s*\|\s*(\d+)\s*\|\s*(\d+(?:\.\d+)?)\s*%"
            for match in re.finditer(table_row,sentence):
                mismatch(label,match[1],False)
                mismatch(label,match[2],True)
    return list(dict.fromkeys(errors))


def static_checks(raw):
    text = prose(raw)
    flat = " ".join(text.split())
    journal = re.findall(r"\\journal\s*\{([^{}]+)\}", raw)
    previous = sorted(set(re.findall(r"\b(?:Technovation|JSIS)\b", flat, flags=re.I)))

    blocks = environments(raw,"highlights")
    items = re.split(r"\\item\b(?:\s*\[[^\]]*\])?",blocks[0])[1:] if len(blocks)==1 else []
    lengths = [len(" ".join(prose(item).split())) for item in items]

    abstracts = environments(raw,"abstract")
    abstract = " ".join(prose(abstracts[0]).split()) if len(abstracts)==1 else ""
    words = re.findall(r"\b[\w]+(?:[-’'][\w]+)*\b",abstract)
    forbidden_counts = re.findall(r"(?<![\d.,])(?:97|552|1,?445|19,?884)(?!\d|[.,]\d)",abstract)

    body_raw = re.sub(r"\\begin\{frontmatter\}.*?\\end\{frontmatter\}","",raw,flags=re.S)
    for name in ("abstract","highlights","keyword"):
        body_raw = re.sub(r"\\begin\{"+name+r"\}.*?\\end\{"+name+r"\}","",body_raw,flags=re.S)
    body = prose(body_raw)
    authority = re.compile(r"\b(?:preserv\w*[^.;!?]{0,85}?(?:maintainer[^.;!?]{0,40}?authority|authority[^.;!?]{0,35}?maintainer\w*)|"
                           r"human\s+(?:(?:maintainer|final)\s+){0,2}decision\s+authority)\b",re.I)
    authority_hits = [m[0] for s in sentences(body) for m in authority.finditer(" ".join(s.split()))]
    forbidden_terms = re.findall(r"\b(?:risk detection accuracy|review quality improvement|45\s+(?:unique|independent)\s+participants)\b",flat,re.I)

    zero_errors = []
    eligible = r"project[- ]wide|canonical\s+arrangement|all four (?:core )?(?:governance |review )?functions|core[- ]4"
    scope = r"\b(?:publicly\s+observable|observable|audited|frozen\s+(?:documentation\s+)?snapshot|in (?:the|our) frozen audit)\b"
    for s in sentences(text):
        s = " ".join(s.split())
        if (re.search(r"(?<!\d)0\s*/\s*50\b",s) or
            (re.search(r"(?<![\d.])0(?:\.0+)?\s*%",s) and re.search(eligible,s,re.I))) and not re.search(scope,s,re.I):
            zero_errors.append(s[:160])
    legacy = sorted(set(re.findall(r"(?<![\d.])0\.(?:289|513|622)(?!\d)",flat)))
    try:
        conflicts = inconsistent_claims(text,expected_counts())
    except (OSError,ValueError) as error:
        conflicts = [str(error)]
    filler = re.findall(r"(?im)^\s*(Together,\s+these|Taken together,|It is worth noting that|"
                           r"It is important to note that|Overall, these findings)",body)

    return [
        ("Journal and venue residue",journal==["Journal of Systems and Software"] and not previous,
         f"journal={journal}; old venues={previous}"),
        ("Five Research Highlights <= 85 characters",len(lengths)==5 and all(0<n<=85 for n in lengths),f"lengths={lengths}"),
        ("Abstract <= 250 words; no secondary counts",len(abstracts)==1 and 0<len(words)<=250 and not forbidden_counts,
         f"words={len(words)}; blocked counts={forbidden_counts}"),
        ("Decision-authority repetition <= 4",len(authority_hits)<=4,f"main-body mentions={len(authority_hits)}"),
        ("Prohibited outcome and cohort claims",not forbidden_terms,str(forbidden_terms)),
        ("Snapshot-qualified zero findings",not zero_errors,str(zero_errors)),
        ("50-repository claims and legacy scores",not legacy and not conflicts,f"legacy={legacy}; conflicts={conflicts}"),
    ], filler


def compile_check(path):
    missing = [tool for tool in ("latexmk","pdflatex","bibtex") if shutil.which(tool) is None]
    if missing:
        return False,"Missing TeX tools: "+", ".join(missing)
    with TemporaryDirectory(prefix="jss-gates-") as temp:
        command=["latexmk","-norc","-pdf","-interaction=nonstopmode","-halt-on-error","-no-shell-escape",
                 f"-outdir={Path(temp).as_posix()}",path.name]
        try:
            result=subprocess.run(command,cwd=path.parent,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  encoding="utf-8",errors="replace",timeout=180,check=False)
        except (OSError,subprocess.TimeoutExpired) as error:
            return False,str(error)
        log=Path(temp)/f"{path.stem}.log"
        final_log=log.read_text(encoding="utf-8",errors="replace") if log.exists() else ""
        problems=[l.strip() for l in final_log.splitlines() if re.search(
            r"(?:Citation|Reference).*undefined|undefined (?:references|citations)|"
            r"(?:File .*not found|I can.t find file)|Fatal error",l,re.I)]
        if result.returncode or not (Path(temp)/f"{path.stem}.pdf").is_file():
            output=[s.strip() for s in result.stdout.splitlines() if re.search(r"! |error|missing|not found",s,re.I)]
            return False,f"latexmk exit {result.returncode}; "+ " / ".join((problems or output)[-5:])
        return not problems,(" / ".join(problems) if problems else "PDF produced; no undefined citations or references and no missing figures")


def run(path):
    rows, warnings=static_checks(expand(path))
    success, detail=compile_check(path)
    rows.append(("LaTeX + BibTeX, citations, references and figures",success,detail))
    return rows,warnings


def print_results(rows,warnings):
    for i,(name,passed,detail) in enumerate(rows,1):
        print(f"{i:02} {'PASS' if passed else 'FAIL'} {name} | {detail}")
    print("ADVISORY GPT-style transitions | "+(", ".join(warnings) if warnings else "none"))


def self_test():
    fixture=r"""\documentclass{elsarticle}
\usepackage{graphicx}
\journal{Journal of Systems and Software}
\begin{document}
\begin{frontmatter}
\title{Gate fixture}
\begin{abstract}Exact recovery reached 97.4\% in the controlled study.\end{abstract}
\begin{highlights}
\item A short validated statement.
\item Another short validated statement.
\item A third statement.
\item A fourth statement.
\item A fifth statement.
\end{highlights}
\end{frontmatter}
\section{Checks}\label{sec:checks}
In the audited snapshot, 0/50 had a canonical project-wide arrangement.
AI-use policy or disclosure: 25/50. Section~\ref{sec:checks} cites \cite{fixture}.
\includegraphics[width=3cm]{test_figure.pdf}
\bibliographystyle{elsarticle-num}
\bibliography{fixture}
\end{document}
"""
    with TemporaryDirectory(prefix="jss-selftest-") as temp:
        root=Path(temp)
        source=root/"fixture.tex"
        for name in ("elsarticle.cls","elsarticle-num.bst"):
            shutil.copyfile(WORK/"manuscript"/name,root/name)
        shutil.copyfile(WORK/"figures/fig_governance_gap.pdf",root/"test_figure.pdf")
        (root/"fixture.bib").write_text("@misc{fixture,title={Gate fixture},author={Fixture, A.},year={2026}}\n",encoding="ascii")
        source.write_text(fixture,encoding="utf-8")
        passing, advisory=run(source)
        print("POSITIVE FIXTURE")
        print_results(passing,advisory)
        assert all(row[1] for row in passing) and not advisory
        broken=(fixture.replace("Journal of Systems and Software","Technovation")
                .replace("A short validated statement.","x"*86)
                .replace("97.4","552")
                .replace("In the audited snapshot, ","").replace("25/50","24/50")
                .replace("Section~\\ref{sec:checks}","Section~\\ref{missing}")
                .replace("AI-use policy","\nTaken together, risk detection accuracy.\n"
                         +"Human decision authority. "*5+"\nAI-use policy"))
        source.write_text(broken,encoding="utf-8")
        failing, advisory=run(source)
        print("NEGATIVE FIXTURE")
        print_results(failing,advisory)
        assert all(not row[1] for row in failing) and advisory
        source.write_text(fixture.replace("test_figure.pdf","missing_figure.pdf"),encoding="utf-8")
        assert compile_check(source)[0] is False
        source.write_text(fixture.replace(r"\cite{fixture}",r"\cite{missing_key}"),encoding="utf-8")
        assert compile_check(source)[0] is False
        assert inconsistent_claims("The audit found 24/50 repositories had AI-use policy or disclosure.", expected_counts())
        assert not inconsistent_claims("The audit found 25/50 repositories had AI-use policy or disclosure.",expected_counts())
        assert inconsistent_claims("24 out of 50 repositories had AI-use policy or disclosure.", expected_counts())
        assert inconsistent_claims("Policy / disclosure | 24 | 48%", expected_counts())
        assert static_checks(r"Unrelated completion was 0\%.")[0][5][1]
        assert not static_checks(r"Canonical project-wide arrangement was 0\%.")[0][5][1]
        print("SELF-TEST PASS | eight positive and eight negative gates, missing figure and citation, number and zero-scope cases")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tex",type=Path,nargs="?")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    if args.tex is None or args.tex.suffix.casefold()!=".tex" or not args.tex.is_file():
        parser.error("provide an existing .tex root file or use --self-test")
    try:
        rows,warnings=run(args.tex.resolve())
    except (ValueError,OSError) as error:
        print(f"FAIL Input preparation | {error}")
        return 2
    print_results(rows,warnings)
    return int(not all(row[1] for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
