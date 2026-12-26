<p align="center">
  <img src="docs/freightguard-logo.svg" alt="FreightGuard Logo" width="640" />
</p>

# FreightGuard AI — Smart Freight Bill Checker

> **In one sentence:** FreightGuard AI reads shipping documents (PDFs), compares them against the agreed carrier contract, automatically catches billing mistakes and hidden overcharges, and writes a ready-to-send dispute memo.

Built as an **AI & Data Science portfolio project** (and ready to expand into an **M.Tech final project**).

---

## The Real-World Problem (Why Logistics Companies Need This)

When a company ships goods using a trucking or logistics provider (a **carrier**), there are **4 separate documents** for a single trip:

| Document | Plain-English Meaning |
|---|---|
| **Rate Card (Contract)** | The agreed price list before shipping (base price, fuel surcharge %, free waiting hours, allowed extra fees). |
| **Bill of Lading (BoL)** | The pickup receipt — proves what was loaded, how many cartons, and the verified weight. |
| **Proof of Delivery (POD)** | The delivery receipt — proves what actually arrived, if anything was damaged/missing, and truck gate-in/gate-out times. |
| **Freight Invoice** | The bill sent by the carrier asking to be paid. |

**The gap:** Because these documents come in different formats (with different abbreviations like `"JNPT Nhava Sheva"` instead of `"INNSA"`), teams often check them slowly in spreadsheets. Companies lose **2–5% of their shipping budget** to:
- Charging more than the agreed base rate
- Charging a higher fuel surcharge than agreed
- Billing for heavier weight than what was actually shipped
- Sending the **same bill twice** with a slightly changed invoice number
- Charging waiting-time (**detention**) fees that don't match delivery timestamps
- Charging for missing/damaged goods
- Adding surprise unapproved extra fees (**accessorials**)
- **Subtle Margin Creep:** Adding tiny extra amounts across 4 fields at once so each individual fee stays *just under* normal warning limits!

---

## How FreightGuard AI Solves It (5 Simple Steps)

```mermaid
flowchart LR
    A["1. Read PDFs\n(BoL, POD, Invoice)"] --> B["2. Match Names & Codes\n(Entity Resolution)"]
    R["Carrier Contract\n(Rate Card)"] --> B
    B --> C["3a. Check 7 Contract Rules\n(Exact Math)"]
    B --> D["3b. ML Anomaly Models\n(Catch Subtle Drift)"]
    C --> E["4. Flag Overcharges\n& Explain Why"]
    D --> E
    E --> F["5. Write Dispute Memo\n& Show in Dashboard"]
```

1. **Read the PDFs (`src/extraction/`)** — Extracts shipment IDs, weights, dates, quantities, wait times, and charges from BoL, POD, and Invoice PDFs.
2. **Match Everything Together (`src/matching/`)** — Even when a carrier writes `"SWIFTLINE INDIA"` on an invoice and `"SwiftLine Multimodal"` in the contract, or `"JNPT Nhava Sheva"` instead of `"INNSA"`, fuzzy text matching + TF-IDF cosine similarity connects them to the exact right trip and rate card.
3. **Check With Two Brains (`src/audit/` + `src/ml/`):**
   - **Rule Engine (Brain 1):** Checks 7 strict contract clauses (exact math, duplicate bills, timestamps).
   - **Machine Learning (Brain 2):** Learns what normal bills look like using **Isolation Forest**, **Random Forest**, and **HistGradientBoosting** to catch sneaky stacked overcharges (*subtle margin creep*) that slip past fixed rules.
4. **Write a Proof-Backed Dispute Memo (`src/dispute/`)** — Automatically creates a clear email/memo quoting the exact contract clause, the billed amount, the expected amount, and the INR amount to deduct.
5. **Interactive Web Dashboard (`backend/` + `frontend/`)** — Lets reviewers explore sample PDF packets, inspect explanations, view benchmark charts, browse rate cards, or upload their own 3 PDFs for a live audit.

---

## Results at a Glance (375 Unseen Test Shipments)

*Full auto-generated tables and charts: [`artifacts/benchmark_summary.md`](artifacts/benchmark_summary.md) & `artifacts/plots/`*

| Approach | Precision | Recall | F1 Score | Money Recovered |
|---|---:|---:|---:|---:|
| Rules Only (no AI) | 1.000 | 0.878 | 0.935 | 98.1% (₹14,55,511) |
| Isolation Forest (Unsupervised ML) | 0.864 | 0.724 | 0.788 | 30.5% (₹4,52,280) |
| Random Forest (Supervised ML) | 1.000 | 1.000 | 1.000 | 100.0% (₹14,83,207) |
| HistGradientBoosting (Supervised ML) | 0.984 | 1.000 | 0.992 | 100.0% (₹14,83,207) |
| **Hybrid (Rules + ML)** | **0.984** | **1.000** | **0.992** | **100.0% (₹14,83,207)** |

- **PDF Extraction:** `100.0%` field-level F1 across 120 generated PDFs (40 full BoL/POD/Invoice packets).
- **3-Way Matching:** `100.0%` carrier alias, lane, and full match accuracy.
- **Biggest Finding:** On **`SUBTLE_MARGIN_CREEP`** (small stacked overcharges hidden below rule limits), **Rules Only caught `0.0%`**, while **Hybrid (Rules + ML) caught `100.0%`**.

> **Honest Note:** The test dataset is a reproducible synthetic freight dataset (1,500 shipments + 120 PDFs) with realistic noise and aliases because real carrier invoices are private. Real-world scanned PDFs and messy handwritten PODs will naturally score lower — see the M.Tech roadmap below for how this can be extended with OCR/LayoutLMv3 on public datasets.

---

## Want a Beginner-Friendly Walkthrough?
Read **[`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md)** for:
- A step-by-step real-life example (in plain English)
- A simple glossary of logistics & AI terms
- Folder-by-folder map of the codebase
- Ready-to-use **interview & M.Tech viva Q&A**

---

## How to Run on Your Computer

```powershell
# 1. Install Python packages
pip install -r requirements.txt

# 2. Generate dataset, PDFs, train ML models & create benchmark plots
python run_pipeline.py

# 3. Build the React dashboard
cd frontend
npm install
npm run build
cd ..

# 4. Start the web app
python -m uvicorn backend.main:app --reload --port 8000
```

Open **http://127.0.0.1:8000** in your browser.  
API interactive documentation is available at **http://127.0.0.1:8000/docs**.

---

## Folder Map

```text
├── docs/HOW_IT_WORKS.md      # Plain-English guide, example & interview Q&A
├── run_pipeline.py           # Runs the entire data + AI + benchmark pipeline
├── src/
│   ├── config.py             # Tolerances, hub aliases, carrier list, file paths
│   ├── data_generator.py     # Builds rate cards, 1,500 shipments & 120 sample PDFs
│   ├── extraction/           # Reads PDF text & measures extraction F1
│   ├── matching/             # Connects messy names/codes across documents
│   ├── audit/                # 7 deterministic contract billing rules
│   ├── ml/                   # Feature engineering, model training & risk explanations
│   └── dispute/              # Generates proof-backed dispute memos
├── backend/main.py           # FastAPI server connecting AI engine to the UI
├── frontend/                 # React + Vite interactive control tower dashboard
├── artifacts/                # Saved ML models, benchmark reports & chart PNGs
├── data/                     # Rate cards, CSV dataset & generated PDF packets
└── tests/test_pipeline.py    # Automated verification checks
```

---

## Next Steps for M.Tech Final Project / Thesis
1. Add scan blur/rotation noise and compare **pypdf vs. PaddleOCR/DocTR vs. LayoutLMv3/VLM** on public document datasets (`SROIE`, `CORD`, `FUNSD`).
2. Add **SHAP** waterfall plots and probability calibration curves.
3. Add optional **LLM-powered dispute memo polishing** evaluated strictly for zero hallucination / citation faithfulness.
