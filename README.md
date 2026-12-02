# EvidenceComplete

### Problem

**How do we prove an AI municipal plan review did not silently skip an applicable requirement — or hallucinate a confident pass when project evidence is missing, split across reports, or buried visually inside a drawing callout?**

A municipal review assistant can be 95% accurate on the checks it happens to retrieve and still be unsafe in production if it silently evaluates only 70% of the applicable governing specifications. `EvidenceComplete` separates **answer fluency** from **review completeness**.

Every applicable requirement in a submittal review is forced to terminate in one of five explicit, auditable states:

- `SUPPORTED_PASS` — backed by at least one governing specification citation **and** at least one entailing project evidence citation
- `SUPPORTED_FAIL` — backed by exact observed vs. required values, sheet/report coordinates, or superseded standard detection
- `INSUFFICIENT_EVIDENCE` — calibrated abstention when a required report, schedule, or dimension callout is absent from the package
- `NOT_APPLICABLE` — explicitly excluded before plan inspection with recorded condition rationale
- `UNRESOLVED_SYSTEM_ERROR` — fault-isolated parser, retrieval, or upstream model exception (`silent_skips == 0` invariant)

---

### Why This Matters

Municipal capital project reviews (e.g., 60% arterial roadway submittals) require checking plan sets, standard plates, geotechnical explorations, and stormwater hydraulic reports simultaneously against local standards that evolve across editions. Generic document-RAG breaks down on four domain bottlenecks:

1. **Applicability vs. similarity**: Retrieving a semantically similar paragraph does not establish whether a rule governs an arterial vs. local street or a 60% vs. 100% submittal.
2. **Multimodal drawing evidence**: Critical values (such as curb-ramp running slopes or layer stacks) frequently appear only in drawing callouts rather than body text.
3. **Cross-document reasoning**: A subgrade check can depend simultaneously on a Geotechnical Report Plasticity Index (`PI > 18`), a plan typical section (`C-201`), and a municipal specification (`§205.04`).
4. **Overconfidence under missing evidence**: Standard RAG pipelines routinely guess `PASS` when a required drainage HGL calculation report is omitted from the upload.

---

### Architecture

```text
Jurisdiction Corpus (Omaha 2024 + Archived 2019)
  ↓
PyMuPDF Document Parser + 144-DPI Visual Sheet Renderer
  ↓
Hierarchy Extraction & Requirement Compiler (ScaleDown Extract + Rule Normalizer)
  ↓
Versioned Atomic Requirement Registry (36 Omaha Rules + Version Diff Engine)
  ↓
Applicability Engine ──► Locked Review Manifest (Expected Checks Recorded First)
                                         │
Project Plans & Reports (G-001..C-401, GEO-101, HYD-101)
  ↓                                      │
Dual-Lane Index (BM25 + 256-d Dense + Visual Sheet Crops)
  ↓                                      │
Hybrid Retrieval + Engineering Reranker  │
  ↓                                      │
ScaleDown Context Compressor (/compress/raw/)
  ↓                                      │
Evidence Sufficiency Gate (Separate Call Before Verdict)
  ↓                                      │
Deterministic Predicate / Cross-Doc / ScaleDown Classify CDM ◄─┘
  ↓
Citation Entailment Verifier + Prompt-Injection Guard
  ↓
Coverage Auditor (assert expected - resolved == 0)
  ↓
Auditable Review Matrix + Highlighted Sheet Regions + Reproducible Eval Suite
```

---

### Dataset

- **Governing corpus**: Modeled on public **City of Omaha Public Works** 2024 Standard Specifications, PROWAG / Omaha Curb Ramp Standard Plates (`Plate 104-R3` vs. superseded `2019 Plate 104-R1`), and the Omaha Stormwater & Traffic Design Manual (`36` compiled atomic rules across `deterministic`, `semantic`, and `judgment_required` categories).
- **Submittal fixtures**: Programmatically generated vector PDF plan sets (`G-001`, `C-201`, `C-301`, `C-401`), Geotechnical Exploration Reports (`GEO-101`), and Stormwater HGL Reports (`HYD-101`) with exact ground-truth mutations and normalized `[x0, y0, x1, y1]` bounding boxes:
  - `proj-omaha-compliant`: *72nd & Dodge Corridor Rehab — 60% Compliant Baseline* (`30/30` applicable `SUPPORTED_PASS`, `6` `NOT_APPLICABLE`, `0` silent skips).
  - `proj-omaha-mutated`: *Maple St Corridor — 60% Stress-Test Submittal* (`5` controlled violations including visual-only ramp slope, cross-doc geotech mismatch, undersized 12" storm pipe, and obsolete 2019 plate; `3` missing-evidence abstentions; `1` embedded prompt-injection directive).

---

### Requirement Representation

```json
{
  "requirement_id": "OMAHA-PV-002",
  "jurisdiction": "City of Omaha",
  "source_document": "City of Omaha Standard Specifications for Public Works Construction (2024)",
  "source_version": "2024",
  "section": "301.02",
  "source_page": 118,
  "rule_type": "deterministic",
  "subject": "Aggregate base course",
  "predicate": "aggregate_base_thickness_in",
  "operator": ">=",
  "value": 6.0,
  "unit": "in",
  "conditions": ["discipline == roadway", "road_class == arterial"],
  "required_evidence": ["typical_section", "base_course_callout"],
  "sheet_hints": ["C-201"],
  "compiler_confidence": 0.96
}
```

---

### Evaluation Methodology & Actual Measured Results

Suite `omaha_demo_v1` evaluates **50 ground-truth cases** across **8 controlled mutation families** (`pavement_depth_mutation`, `visual_only_evidence`, `cross_document_split`, `standard_revision_mutation`, `pipe_diameter_mutation`, `missing_evidence_abstention`, `missing_note_and_injection`, `irrelevant_scope_applicability`, plus `unwritten_municipal_context`).

| System | Coverage | Silent Skips | Recall@10 | Citation Precision | Violation F1 | Violation FNR | Unsupported Verdicts | Calibration ECE |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **LLM Full-Text Baseline** | 100.0% | 0 | 94.7% | 75.0% | 88.9% | 20.0% | 18.0% | 0.109 |
| **Vector RAG Top-k** | 100.0% | 0 | 89.5% | 72.7% | 75.0% | 40.0% | 18.0% | 0.125 |
| **Hybrid Retrieval + Reranker** | 100.0% | 0 | 97.4% | 100.0% | 88.9% | 20.0% | 0.0% | 0.054 |
| **EvidenceComplete (Proposed)** | **100.0%** | **0** | **100.0%** | **100.0%** | **100.0%** | **0.0%** | **0.0%** | **0.035** |

*Note: All numbers above are produced directly by executing `python -m evals.run --suite omaha_demo_v1` over the synthetic Omaha benchmark. They are engineering benchmark measurements on controlled fixtures, not claims about field production accuracy.*

---

### Failure Analysis

In `CASE-050` (`OMAHA-PV-005`, *Unwritten Municipal Context*), ground truth reflects an out-of-band prior-phase shop drawing approval for `1.25"` epoxy dowels while the uploaded PDF sheet `C-201` omits the dowel diameter callout. `EvidenceComplete` returns `INSUFFICIENT_EVIDENCE` rather than guessing `SUPPORTED_PASS`. While scored as a strict case mismatch (`49/50` exact match), this illustrates the intended safety boundary: unwritten project history cannot be verified from the submittal alone and must be confirmed via the **Senior Engineer Judgment** panel, which automatically promotes overrides into the `engineer_regression_v1` suite.

---

### Module 2 — SpecGraph Regression Lab (`Municipal Standards CI`)

Municipal engineering standards are versioned dependency systems, not static PDFs. When a city revises specifications, standard plates, or special provisions, existing compliance checks can silently become invalid. `SpecGraph Regression Lab` (`/specgraph` & `/specgraph/evals`) answers: **“Are the requirements and checks our review engine relies on still valid after the governing corpus changed?”**

- **Verified Omaha Source Event (`700-23 → 700-02`)**: Reproduces the real City of Omaha public review-comment resolution where Section 700 sanitary-sewer tap clauses referenced obsolete `Standard Plate 700-23` after plate renumbering and had to retarget to `Standard Plate 700-02` (`REFERENCE_RETARGETED`), discovering `3` dependent requirement nodes, `2` automated compliance checks, and `1` boilerplate specification template via relational graph traversal (`sg_graph_edges`).
- **Multi-Jurisdiction Generalization (`Omaha 2020→2024` & `Lincoln 2020→2026 + SP-14`)**: Runs the identical composite-keyed `(jurisdiction, edition, document_family, section_id)` 7-stage cascade matcher across Lincoln’s 2020 vs. 2026 specifications and Approved Special Provision overrides (`EXCEPTION_ADDED`), while preventing cross-jurisdiction plate collisions (`Omaha Plate 700-02 Sewer Tap` vs. `Lincoln Plan 700-02 Curb Inlet`).
- **Three-Pane Drift & Multimodal Plan Impact UI (`/specgraph`)**: Side-by-side SHA-256-verified historical PDF page bbox, typed 12-class diff + authority precedence stack, current PDF page bbox, human migration confirmation, and live **Plan-Set Regression Impact** (`POST /api/projects/{id}/regression`).
- **80-Pair, 6-Baseline Benchmark (`python -m evals.run_specgraph --suite nebraska_ci_v1`)**:

| System | Recall@5 | MRR | Macro F1 (12-Class) | Material Recall | Stale-Ref Recall | Hard-Neg False Alert | ECE |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Page-Level Text Diff** | 100.0% | 0.993 | 27.5% | 100.0% | 0.0% | 73.7% | 0.484 |
| **BM25 Lexical Only** | 100.0% | 0.979 | 34.6% | 92.9% | 0.0% | 36.8% | 0.292 |
| **Dense Embeddings Only** | 100.0% | 0.972 | 34.8% | 69.0% | 0.0% | 36.8% | 0.297 |
| **LLM “Compare These Docs”** | 100.0% | 0.979 | 71.9% | 92.9% | 72.7% | 21.1% | 0.108 |
| **Hybrid + Reranker** | 100.0% | 1.000 | 77.5% | 100.0% | 100.0% | 2.6% | 0.113 |
| **SpecGraph CI (Proposed)** | **100.0%** | **1.000** | **100.0%** | **100.0%** | **100.0%** | **0.0%** | **0.044** |

---

### ScaleDown AI Integration (`api.scaledown.xyz`)

Configured via `SCALEDOWN_API_KEY` (`backend/.env` or `/settings` in the UI):

- `POST /compress/raw/` — Compresses retrieved multi-sheet context packets prior to semantic evaluation while recording exact token reduction ratios.
- `POST /classify` — Evaluates rubric labels with softmax-normalized probability distributions used for ECE calibration.
- `POST /v1/chat/completions` (`model="extract"` / `model="summarize"`) — Compiles raw specification text into flat `$ref`-free JSON schemas and summarizes engineering rationale.
- Untrusted PDF text is scanned and sanitized before model invocation so embedded prompt-injection notes cannot alter compliance verdicts.

---

### How to Reproduce

#### 1. Backend API & Reproducible Benchmark (`:8000`)

```bash
cd backend
cp .env.example .env   # Add SCALEDOWN_API_KEY=your_key (optional for offline deterministic mode)
uv sync
uv run pytest -v
uv run python -m evals.run --suite omaha_demo_v1
uv run uvicorn app.main:app --reload --port 8000
```

Running `evals.run` writes `backend/results/omaha_demo_v1/{metrics.json, per_case.csv, failures/, retrieval_traces/, report.html}`.

#### 2. Next.js 16 Frontend (`:3000`)

```bash
pnpm install
pnpm dev
```

Open `http://localhost:3000` to inspect the **Submittal Review Matrix**, click any citation to jump to its highlighted drawing region, trigger **Simulate Parser Fault** (`UNRESOLVED_SYSTEM_ERROR` with `0` silent skips), compare **2019 → 2024 Omaha Standards**, or run the **50-Case Benchmark** live.

---

### Limitations

1. **Synthetic engineering drawings**: Plan sheets (`G-001`..`C-401`) are clean programmatic vector CAD fixtures designed for exact ground-truth mutation testing; they do not capture the full messiness of consultant scans, hand markups, skewed OCR, or complex CAD xref layers.
2. **Not for professional engineering sign-off**: All outputs are assistive reliability experiments and do not constitute licensed Professional Engineer (P.E.) design approval.

---

### Production Extensions

- **Review-learning loop at scale**: Promoting engineer disagreements (`retrieval_miss`, `applicability_error`, `standard_version_mismatch`) into jurisdiction-specific regression gates triggered on every prompt, parser, or specification update.
- **High-resolution VLM tile indexing**: Sliding-window visual tiling over dense 36"×24" plan sheets (profiles, cross-sections, general notes tables) with coordinate re-projection.
- **Asynchronous multi-hundred-page ingestion**: Queue-backed page rendering and incremental delta re-reviews when revised submittal sheets are uploaded.

---

### License

MIT
