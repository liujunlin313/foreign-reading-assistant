"""Build compact, offline dictionaries from NLTK's WordNet 3.0 and OMW 1.4 archives."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile


def save(destination, name, rows):
    with (destination / (name + ".tsv.gz")).open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0, compresslevel=9) as stream:
            for key, value in sorted(rows.items()):
                stream.write(f"{key}\t{value}\n".encode())


def lines(archive, name):
    with archive.open(name) as member, io.TextIOWrapper(member, encoding="utf-8") as stream:
        yield from stream


def compile_archives(wordnet, omw, out):
    destination = out / "data"
    licenses = out / "licenses"
    destination.mkdir(parents=True, exist_ok=True)
    licenses.mkdir(parents=True, exist_ok=True)
    concepts, lexemes = {}, defaultdict(list)
    with ZipFile(wordnet) as source:
        for suffix, pos in (("noun","n"), ("verb","v"), ("adj","a"), ("adv","r")):
            for line in lines(source, "wordnet/data." + suffix):
                if line.startswith(" "):
                    continue
                fields, gloss = line.rstrip().split(" | ", 1)
                concepts[fields.split()[0] + "-" + pos] = gloss.strip()
        for line in lines(source, "wordnet/index.sense"):
            key, offset, rank, frequency = line.split()
            lemma, sense = key.rsplit("%", 1)
            pos = {"1":"n","2":"v","3":"a","4":"r","5":"a"}[sense[0]]
            synset = offset + "-" + pos
            lexemes[lemma.replace("_"," ").casefold()].append((-int(frequency), int(rank), synset))
        save(destination, "definitions", concepts)
        save(destination, "en", {word:" ".join(dict.fromkeys(record[2] for record in sorted(senses)))
                                 for word, senses in lexemes.items()})
        exceptions = defaultdict(list)
        for pos in ("verb","noun","adj","adv"):
            for line in lines(source, f"wordnet/{pos}.exc"):
                word, *forms = line.split()
                exceptions[word.replace("_"," ")].extend(f.replace("_"," ") for f in forms)
        save(destination, "en-exceptions", {key:"|".join(dict.fromkeys(value)) for key,value in exceptions.items()})
        (licenses / "WordNet.txt").write_bytes(source.read("wordnet/LICENSE"))
    counts = {"en":len(lexemes)}
    with ZipFile(omw) as source:
        for code, language in (("jpn","ja"), ("cmn","zh")):
            prefix = "omw-1.4/" + ("cow" if code == "cmn" else code) + "/"
            records = defaultdict(list)
            for line in lines(source, prefix + "wn-data-" + code + ".tab"):
                if line.startswith("#"):
                    continue
                fields = line.rstrip("\r\n").split("\t")
                if len(fields) == 3 and fields[1].endswith(":lemma") and fields[0] in concepts:
                    records[fields[2].strip().replace("_"," ").casefold()].append(fields[0])
            save(destination, language, {word:" ".join(dict.fromkeys(senses)) for word,senses in records.items()})
            counts[language] = len(records)
            for name in source.namelist():
                if name.startswith(prefix) and Path(name).name.lower().startswith(("license", "citation", "readme")):
                    (licenses / (code + "-" + Path(name).name)).write_bytes(source.read(name))
    provenance = {"entries":counts, "definitions":len(concepts), "sha256":{
        path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (wordnet, omw)}}
    (destination / "manifest.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2)+"\n",encoding="utf8")
    print(json.dumps(provenance))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wordnet",type=Path)
    parser.add_argument("omw",type=Path)
    parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parents[1]/"reader_lexicon")
    args=parser.parse_args()
    compile_archives(args.wordnet,args.omw,args.out)
