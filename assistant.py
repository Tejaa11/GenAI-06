"""Ask questions about a folder of PDFs and Excel workbooks."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

from openpyxl import load_workbook
from pypdf import PdfReader


@dataclass(frozen=True)
class Passage:
    location: str
    text: str


def chunks(location, text):
    words = text.split()
    for start in range(0, len(words), 140):
        yield Passage(location, " ".join(words[start:start + 160]))
        if start + 160 >= len(words):
            break


def read_file(path):
    if path.suffix.lower() == ".pdf":
        for i, page in enumerate(PdfReader(path).pages, 1):
            yield from chunks(f"{path.name}, page {i}", page.extract_text() or "")
        return
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            rows = sheet.values
            headers = next(rows, ())
            for index, row in enumerate(rows, 2):
                parts = []
                for col, value in enumerate(row):
                    if value is not None:
                        label = headers[col] if col < len(headers) and headers[col] else f"Column {col+1}"
                        parts.append(f"{label}: {value}")
                yield from chunks(f"{path.name}, {sheet.title}, row {index}", " | ".join(parts))
    finally:
        book.close()


def load(source):
    if not source.exists():
        raise ValueError(f"Source path does not exist: {source}")
    files = sorted(source.iterdir()) if source.is_dir() else [source]
    passages = []
    for path in files:
        if path.is_file() and not path.name.startswith("~$") and path.suffix.lower() in {".pdf", ".xlsx"}:
            try:
                passages.extend(read_file(path))
            except Exception as exc:
                raise ValueError(f"Could not read {path.name}: {exc}") from exc
    if not passages:
        raise ValueError("No readable passages. Use text-based PDFs or .xlsx sheets with a header and data rows.")
    return passages


STOP = set("a an and are at be by do does each for from how in is it many much of on or the to was were what when which who with".split())


def tokens(text):
    return {w for w in re.findall(r"[^\W_]+", text.casefold()) if w not in STOP}


def ollama(endpoint, payload):
    request = Request("http://127.0.0.1:11434/api/" + endpoint, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def embed(texts):
    return ollama("embed", {"model": "nomic-embed-text:v1.5", "input": texts})["embeddings"]


class Index:
    def __init__(self, passages, semantic):
        self.passages = passages
        self.terms = [tokens(p.text) for p in passages]
        counts = Counter(t for terms in self.terms for t in terms)
        self.weights = {t: math.log1p(len(passages) / n) for t, n in counts.items()}
        self.vectors = []
        if semantic:
            for start in range(0, len(passages), 16):
                self.vectors.extend(embed(["search_document: " + p.text for p in passages[start:start+16]]))

    def search(self, question):
        query = tokens(question)
        if not query:
            return []
        total = sum(self.weights.get(t, math.log1p(len(self.passages))) for t in query)
        vector = embed(["search_query: " + question])[0] if self.vectors else []
        hits = []
        for i, words in enumerate(self.terms):
            lexical = sum(self.weights[t] for t in words & query) / total
            score = lexical
            if vector:
                # Ollama's embed endpoint returns unit vectors.
                similarity = sum(a*b for a, b in zip(vector, self.vectors[i]))
                if lexical < 0.18 and similarity < 0.68:
                    continue
                score = 0.6 * lexical + 0.4 * similarity
            elif lexical < 0.18:
                continue
            hits.append((score, self.passages[i]))
        hits.sort(key=lambda pair: -pair[0])
        return [p for score, p in hits[:3] if score >= hits[0][0] * 0.70]


def respond(index, question, model):
    hits = index.search(question)
    if not hits:
        return "I could not find supporting evidence in these documents."
    evidence = "\n\n".join(f"[{i}] {p.location}\n{p.text}" for i, p in enumerate(hits, 1))
    if model:
        system = ("Use only the numbered excerpts to answer briefly. Preserve counts and units. "
                  "If they do not answer the question, say so. Cite the relevant excerpt numbers in brackets.")
        try:
            reply = ollama("chat", {"model": model, "stream": False, "options": {"temperature": 0},
                           "messages": [{"role": "system", "content": system}, {"role": "user",
                           "content": json.dumps({"excerpts": evidence, "question": question})}]})
            text = reply["message"]["content"].strip()
            if text:
                sources = "\n".join(f"[{i}] {p.location}" for i, p in enumerate(hits, 1))
                return f"{text}\n\nRetrieved sources\n{sources}"
        except (KeyError, ValueError, OSError):
            pass
        return "Local model unavailable. Retrieved excerpts\n" + evidence
    return "Retrieved excerpts\n" + evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=Path(__file__).parent / "samples")
    parser.add_argument("-q", "--question", help="Ask one question and exit")
    parser.add_argument("--semantic", action="store_true", help="Also rank passages with local Nomic embeddings")
    parser.add_argument("--model", help="Generate an answer with an installed Ollama chat model")
    args = parser.parse_args()
    index = Index(load(args.source), args.semantic)
    if args.question is not None:
        print(respond(index, args.question, args.model))
        return
    print(f"Loaded {len(index.passages)} passages. Ask a question, or type /quit to exit.")
    while True:
        try:
            question = input("Ask> ").strip()
        except EOFError:
            return
        if question.lower() in {"/quit", "exit", "quit"}:
            return
        if question:
            print(respond(index, question, args.model))


if __name__ == "__main__":
    try:
        main()
    except (URLError, TimeoutError) as exc:
        sys.exit(f"Local embedding model unavailable ({exc}). Start Ollama or omit --semantic.")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        pass
