# How FreightGuard AI Works (Plain-English Guide)

This guide explains **FreightGuard AI** so **anyone** — a recruiter, professor, teammate, or supply-chain manager — can understand it in 5 minutes.

---

## 1. A Simple Story (How a Real Shipment Goes Wrong)

Imagine a company ships **Auto Components** from **Mumbai Port (`INNSA`)** to **Delhi (`INDEL`)** using **SwiftLine Multimodal**.

- **Before the trip (Contract):** They agreed on **₹55,000** base freight, **13%** fuel surcharge, **4 free waiting hours** at the dock, and **₹850/hr** detention after that.
- **At pickup (BoL):** The warehouse confirms **50 cartons** and **10,000 kg**.
- **At delivery (POD):** The receiver signs that **50 cartons** arrived and the truck waited **5 hours** total (so only `5 - 4 = 1` hour of waiting is billable = **₹850**).
- **2 weeks later (Invoice):** A PDF arrives from `"SWIFTLINE INDIA"` (slightly different name!) shipping from `"JNPT Nhava Sheva"` (port alias!) charging **₹55,000** base, **13%** fuel... **but 6 hours of detention (₹5,100)** instead of 1 hour!

A tired human checking hundreds of PDFs in Excel might miss that ₹4,250 extra charge — **or** miss a bill where every fee is bumped up by just 0.9% at once (*subtle margin creep*).

**FreightGuard AI catches it automatically in under a second** and generates a polite, contract-citing dispute memo asking for a ₹4,250 credit note.

---

## 2. Quick Glossary (No Jargon Left Behind)

### Logistics Terms
- **Carrier:** The trucking/shipping company moving the goods.
- **Lane:** A specific route + truck type (for example: `INNSA-INDEL:FTL` = Mumbai to Delhi, Full Truckload).
- **Bill of Lading (BoL):** Pickup document proving what was loaded and its verified weight.
- **Proof of Delivery (POD):** Delivery receipt showing received quantity, damage notes, and gate-in/gate-out times.
- **Fuel Surcharge (FSC):** Extra % added to cover diesel price changes.
- **Detention:** Waiting-time penalty charged when a truck sits at a warehouse longer than its free hours.
- **Accessorial:** Any extra service fee (e.g., tailgate lift, refrigerated plug, security escort).
- **3-Way Matching:** Comparing **Invoice vs. BoL vs. POD** (plus the Contract Rate Card) to make sure all numbers agree.

### AI & Data Science Terms
- **Entity Resolution:** Recognizing that `"JNPT Nhava Sheva"`, `"Mumbai JNPT"`, and `"INNSA"` all mean the exact same port. We use two signals together: **RapidFuzz** (edit/word similarity) + **character TF-IDF cosine similarity**.
- **Rule Engine (Deterministic):** Clear `if/else` contract math (e.g., *"If billed fuel surcharge > contract + 1.2%, flag it"*). Great for obvious violations with zero guesswork.
- **Anomaly Detection (ML):** Models that learn the pattern of *normal* invoices and spot unusual combinations even when no single rule breaks.
  - **Isolation Forest:** Unsupervised — trained *only* on clean bills to flag odd outliers.
  - **Random Forest & HistGradientBoosting:** Supervised — learn exact patterns of billing errors, including stacked tiny overcharges (`SUBTLE_MARGIN_CREEP`).
- **Precision vs. Recall:**
  - *Precision:* When we flag a bill as wrong, how often is it actually wrong? (Avoids wasting auditor time!)
  - *Recall:* Of all the wrong bills out there, how many did we catch? (Avoids losing money!)
- **Grounded Dispute Memo:** Every rupee and contract clause written in the memo comes directly from verified document facts — nothing is guessed or fabricated.

---

## 3. Why Use Both Rules AND Machine Learning?

| Scenario | Rules Only | ML Only | Hybrid (Rules + ML) |
|---|---|---|---|
| Clear contract breach (e.g., wrong rate, duplicate ID, missing cartons) | Excellent (exact clause!) | Good, but less transparent | **Best** (exact clause + risk score) |
| Subtle Margin Creep (+0.9% base, +1.0% FSC, +2.6% weight, +1.1 hr detention stacked together) | **0% caught** (every field looks "barely ok") | **100% caught** | **Best (100% caught)** |
| Explaining decision to a carrier/auditor | Strong (quotes legal clause) | Needs feature drivers | **Best** (quotes clause + z-score drivers) |

---

## 4. What Each Tab in the Web App Does

1. **Overview:** Executive summary — recovery rate, F1 score, extraction F1, 3-way match rate, and comparison tables.
2. **Audit Explorer:** Click any of the 40 real generated PDF packets, open the actual BoL/POD/Invoice PDFs, inspect matching checks, see which rules/ML drivers fired, and copy the dispute memo.
3. **ML Benchmarks:** Visual charts comparing model scores, recall per error type, financial impact (₹ Lakhs), and top feature importances.
4. **Live PDF Audit:** Upload your own BoL, POD, and Invoice PDFs to run the full pipeline live.
5. **Rate Cards:** Browse the 6 carrier contracts, aliases, allowed accessorials, and legal clauses.

---

## 5. Interview & M.Tech Viva Cheat Sheet

**Q: Why did you build this instead of a delivery tracker or simple forecast?**  
> *"Most portfolios have delivery trackers or basic Prophet notebooks. Freight audit is a real operational pain point where companies lose 2–5% of freight spend to billing errors. It naturally brings together Document AI, Entity Resolution, Anomaly Detection, and Explainable Decision Support."*

**Q: Why not just use an LLM for everything?**  
> *"LLMs are expensive, slower, and unreliable at exact invoice arithmetic. I use deterministic rules for exact contract math, classical ML for subtle anomaly patterns, and keep the dispute memo grounded strictly in verified document facts and contract clauses."*

**Q: Isn't 100% Random Forest score suspicious?**  
> *"Yes — great question! I intentionally document that these benchmarks are on a synthetic corpus where structured numeric features separate cleanly. In real-world production with scanned OCR errors, handwritten POD remarks, and ambiguous disputes, accuracy will be lower. My next planned step for my M.Tech extension is testing OCR/LayoutLMv3 on noisy scanned PDFs and public invoice datasets (SROIE/CORD/FUNSD)."*

**Q: What was your hardest bug during development?**  
> *"When evaluating extraction field-by-field across all 120 PDFs, `invoice.billed_base_inr` initially had only 65% recall while overall F1 looked fine (99.2%). Inspecting the per-field report revealed a regex bug caused by spaces inside multi-word shipping modes (`Container-20ft`). Fixing that raised recall to 100%, and I added an automated regression test for it."*
