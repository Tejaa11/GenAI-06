# Field Notes · GenAI-06 document assistant

Ask questions about text-based PDFs and Excel workbooks from the command line. The included fictional wetlands survey contains a two-page field guide and a four-row observation log. Results identify the PDF page or the workbook sheet and row that supplied each excerpt.

## Run the sample

Use Python 3.10 or newer. From the project folder, run these commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python assistant.py -q "How long is each observation session?"
python assistant.py -q "How many little egrets were observed at Heron Bend?"
```

On Windows, activate the environment with `.venv\Scripts\activate`. Run `python assistant.py` for interactive mode. Type `/quit` to exit. The first sample question retrieves page 1 of the guide. The second retrieves row 2 of the Observations sheet.

## Generate an answer locally

The default mode returns source excerpts. For semantic search and generated answers, start Ollama and install the two models once. No API key is required.

```sh
ollama pull nomic-embed-text:v1.5
ollama pull qwen2.5:3b
python assistant.py --semantic --model qwen2.5:3b -q "How long should an observation session last?"
```

Use either option independently. If the chat model is unavailable, the assistant prints the retrieved excerpts. If semantic search is selected and the embedding service fails, it explains how to switch back to keyword retrieval.

## Use your own documents

Pass a PDF, an XLSX workbook or a directory containing them as the first argument. Each worksheet should have column names in row 1. The reader uses saved cell values. Image-only PDF scans require OCR before ingestion.

```sh
python assistant.py ./my-documents -q "What does the guide say about timing?"
```

## How retrieval works

The reader breaks each PDF page or worksheet row into passages of up to 160 words. Consecutive passages overlap by 20 words and retain the same source location. The index is built in memory when the app starts and is reused during the interactive session. Keyword retrieval scores matching terms by their rarity. Semantic mode adds cosine similarity between the question and passage embeddings. The assistant supplies up to three retrieved passages to the chosen local chat model. A matched passage can be relevant without answering the question, so the output includes source locations for verification.

Run `python -m unittest -v` to test page and row citations, chunk overlap, missing evidence, an empty input folder and the chat-model fallback.

Codex assisted with the implementation, original sample data and tests. The project was inspired by the PDF question-answering and spreadsheet examples in [GenAI-06](https://github.com/devashish10079/GenAI-06).
