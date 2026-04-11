# Legal judgment DOCX formatter

Production-oriented CLI that formats South African–style (and similar) legal judgment Word documents using **four data sources**:

| Input | Role |
|--------|------|
| `given_input.docx` | Raw judgment text |
| `given_output.docx` | Reference formatting (ground truth) |
| `given_style.docx` | Natural-language style guide + optional layout hints |
| `main.dot` / `.dotx` / `.docx` | Word template that supplies real styles (`BoldHead`, `NormalText`, `Blockquote`, …) |

The tool does **not** embed fixed judgment wording or layout. It **parses** the style guide, **learns** transforms by diffing input vs reference, and **applies** only styles that exist on the template.

---

## Architecture (text diagram)

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│  Style guide    │     │  Input vs ref    │     │  Template (.dot)    │
│  .docx          │     │  diff_analyzer   │     │  LibreOffice → OOXML│
└────────┬────────┘     └────────┬─────────┘     └──────────┬──────────┘
         │                       │                          │
         v                       v                          v
┌────────────────────────────────────────────────────────────────────────┐
│                        rule_engine.merge_rules                          │
│   Priority: explicit guide hints → diff-learned maps → template body  │
└────────────────────────────────┬───────────────────────────────────────┘
                                 │
                                 v
┌────────────────────────────────────────────────────────────────────────┐
│  docx_writer.build_document                                            │
│   • Clone template (styles preserved)                                  │
│   • Optionally prepend reference prefix (summary + metadata table)       │
│   • Stream trimmed input paragraphs with resolved styles               │
└────────────────────────────────────────────────────────────────────────┘
```

---

## How each part works

### Style parsing (`style_parser/style_extractor.py`)

- Reads paragraph text for instructions (margins, fonts, “replace `^p^p`”, etc.).
- Pulls **page / section** dimensions from `word/document.xml` when present.
- Extracts quoted Word style tokens (ASCII or curly quotes) only from lines that look like instructions, to avoid treating random quoted phrases as styles.
- Emits a JSON-serialisable config: `page_setup`, `text_rules`, `style_mapping`, `list_rules`.

### Diff learning (`analyzer/diff_analyzer.py`)

- Builds paragraph text sequences (empty lines optional) and runs `difflib.SequenceMatcher` for opcode debugging.
- Uses the guide’s **trim anchor** (e.g. “Judgement”) when provided; accepts spelling variants (`Judgment` / `Judgement`).
- Finds where the **trimmed input** first aligns with the **reference body**, then learns:
  - **Style maps** (long vs short / heading-like lines) via local similarity search.
  - **Patterns** such as `judge_line_uses_boldhead` when a `BoldHead` reference line matches a terminal `J` judge line.
  - **Header table insertion** when the reference has more tables than the input.
- Can deep-copy the reference **body XML** for the editorial prefix (headnote, mini summary, metadata table) so you do not hard-code that structure.

### Template usage (`writer/template_loader.py`)

- `python-docx` needs OOXML. Legacy **binary `.dot`** files are converted with **LibreOffice** (`soffice --headless --convert-to docx`) into a temporary `.docx`, then opened as the style donor.
- The final file is always a **new document cloned from that template**, so built-in / custom styles stay defined in the template—not re-created in code.

### Rule engine (`engine/rule_engine.py`)

- Merges guide-derived defaults (e.g. bold → `BoldHead`, body → `NormalText` when those names exist on the template) with diff-learned `style_map` / `style_map_short` / `learned_patterns`.
- Resolves each paragraph’s style with `resolve_paragraph_style` (judge lines, real bold runs, quotes, headings, numbered paragraphs).

### Transformers

- `transformer/cleaner.py` — spacing / double-break flags from the guide.
- `transformer/formatter.py` — quote detection (ASCII and Unicode quotes) for `Blockquote`.
- `transformer/metadata.py` — optional regex metadata (case number, dates, parties) for extensions / logging.

---

## Setup

```bash
cd /path/to/pdf_format
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**System dependency:** [LibreOffice](https://www.libreoffice.org/) (`soffice` on `PATH`) when using legacy OLE `.dot` templates. Pure `.dotx` / `.docx` templates skip conversion.

---

## CLI usage

```bash
python cli.py \
  --input given_input.docx \
  --style given_style.docx \
  --reference given_output.docx \
  --template main.dot \
  --output final_output.docx
```

Optional flags:

| Flag | Meaning |
|------|---------|
| `--debug` | Verbose behaviour; may cache a converted template next to the source `.dot` |
| `--export-rules rules.json` | Dump merged style config + diff + engine output |
| `--show-diff` | Print `difflib` opcodes for the input vs reference paragraph lists |
| `--no-prefix` | Do not prepend the learned reference prefix (summary / table block) |

---

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

---

## Engineering notes

- **Data-driven:** rules and mappings come from the three Word inputs plus the template’s style table.
- **Modular:** parsers, analyser, engine, writer, and transformers are isolated for junior-friendly navigation.
- **Extensible:** add new pattern keys in `DiffResult.learned_patterns` and teach `resolve_paragraph_style` how to honour them.

---

## Limitations

- Complex layout (fields, TOCs, automatic page numbers) follows whatever the **template** and **copied reference prefix** already contain; the pipeline does not invent field codes.
- Very unusual input/reference pairs may need an additional style-guide instruction or a small extension to the diff heuristics.
