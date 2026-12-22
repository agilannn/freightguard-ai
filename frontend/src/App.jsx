import { useEffect, useMemo, useState } from 'react'

const INR = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

const INR2 = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const pct = (v) => `${(Number(v || 0) * 100).toFixed(1)}%`

function StatusBadge({ status, flagged }) {
  if (status === 'DISPUTE_OPENED') return <span className="badge badge-critical">Dispute Opened</span>
  if (status === 'MANUAL_REVIEW_ML') return <span className="badge badge-warn">ML Anomaly Hold</span>
  if (status === 'APPROVED') return <span className="badge badge-clean">Approved</span>
  return flagged ? (
    <span className="badge badge-critical">Flagged</span>
  ) : (
    <span className="badge badge-clean">Clean</span>
  )
}

function AuditDetailView({ detail }) {
  const [copied, setCopied] = useState(false)
  if (!detail) return null

  const copyMemo = async () => {
    await navigator.clipboard.writeText(detail.dispute_memo.memo_text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div>
      {/* Header summary */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">
              {detail.invoice_id} &middot; {detail.record.carrier_name}
            </h3>
            <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
              {detail.record.origin} &rarr; {detail.record.destination} ({detail.record.mode}) &middot; Contract{' '}
              <code>{detail.record.contract_id}</code>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <StatusBadge status={detail.status} flagged={detail.hybrid_flagged} />
            {detail.ground_truth_label && (
              <span className="badge badge-neutral">GT: {detail.ground_truth_label}</span>
            )}
          </div>
        </div>
        <div className="panel-body">
          <div className="kpi-grid" style={{ marginBottom: 14 }}>
            <div className="kpi-card accent-navy">
              <div className="kpi-label">Billed Total</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {INR2.format(detail.record.billed_total_inr)}
              </div>
              <div className="kpi-meta">Contract Base: {INR.format(detail.record.contract_base_inr)}</div>
            </div>
            <div className="kpi-card accent-red">
              <div className="kpi-label">Rule Disputed</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {INR2.format(detail.rules.total_disputed_inr)}
              </div>
              <div className="kpi-meta">{detail.rules.finding_count} clause violation(s)</div>
            </div>
            <div className="kpi-card accent-amber">
              <div className="kpi-label">ML Risk Score</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {pct(detail.ml.risk_score)}
              </div>
              <div className="kpi-meta">
                HGB {pct(detail.ml.hgb_probability)} &middot; ISO {pct(detail.ml.iso_anomaly_score)}
              </div>
            </div>
            <div className="kpi-card accent-teal">
              <div className="kpi-label">3-Way Match</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {pct(detail.matching.match_confidence)}
              </div>
              <div className="kpi-meta">
                {detail.matching.matched ? 'All docs reconciled' : 'Check mismatch'}
              </div>
            </div>
          </div>

          {detail.pdf_urls && (
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <a className="btn btn-sm" href={detail.pdf_urls.bol} target="_blank" rel="noreferrer">
                View BoL PDF
              </a>
              <a className="btn btn-sm" href={detail.pdf_urls.pod} target="_blank" rel="noreferrer">
                View POD PDF
              </a>
              <a className="btn btn-sm" href={detail.pdf_urls.invoice} target="_blank" rel="noreferrer">
                View Invoice PDF
              </a>
            </div>
          )}
        </div>
      </div>

      {/* 3-Way Entity Resolution Checks */}
      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">3-Way Matching & Entity Resolution</h3>
          <span style={{ fontSize: 12, color: '#64748b' }}>
            Extractor Mean Conf: BoL {pct(detail.extraction.bol.mean_confidence)} &middot; POD{' '}
            {pct(detail.extraction.pod.mean_confidence)} &middot; INV{' '}
            {pct(detail.extraction.invoice.mean_confidence)}
          </span>
        </div>
        <div className="panel-body">
          <div className="check-grid" style={{ marginBottom: 12 }}>
            {Object.entries(detail.matching.checks).map(([key, ok]) => (
              <div key={key} className="check-pill">
                <span>{key.replaceAll('_', ' ')}</span>
                <span className={`badge ${ok ? 'badge-clean' : 'badge-critical'}`}>
                  {ok ? 'PASS' : 'FAIL'}
                </span>
              </div>
            ))}
          </div>
          <div style={{ fontSize: 12.5, color: '#475569', display: 'flex', gap: 18, flexWrap: 'wrap' }}>
            <span>
              <strong>Carrier:</strong> &ldquo;{detail.matching.entity_resolution.carrier.raw}&rdquo; &rarr;{' '}
              <code>{detail.matching.entity_resolution.carrier.carrier_id}</code> (
              {pct(detail.matching.entity_resolution.carrier.score)})
            </span>
            <span>
              <strong>Origin:</strong> &ldquo;{detail.matching.entity_resolution.origin.raw}&rdquo; &rarr;{' '}
              <code>{detail.matching.entity_resolution.origin.hub_code}</code>
            </span>
            <span>
              <strong>Dest:</strong> &ldquo;{detail.matching.entity_resolution.destination.raw}&rdquo; &rarr;{' '}
              <code>{detail.matching.entity_resolution.destination.hub_code}</code>
            </span>
          </div>
        </div>
      </div>

      {/* Findings + ML Drivers */}
      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Contract Audit Findings</h3>
          </div>
          <div className="panel-body">
            {detail.rules.findings.length === 0 ? (
              <div style={{ fontSize: 13, color: '#475569' }}>
                No deterministic contract clause violations triggered.
                {detail.ml.ml_flagged && (
                  <strong style={{ display: 'block', marginTop: 6, color: '#b45309' }}>
                    Flagged by ML anomaly model — probable subtle stacked margin creep.
                  </strong>
                )}
              </div>
            ) : (
              detail.rules.findings.map((f, i) => (
                <div key={i} className={`finding-card ${f.severity}`}>
                  <div className="finding-head">
                    <strong>
                      {f.category} ({f.clause})
                    </strong>
                    <span className={`badge ${f.severity === 'MEDIUM' ? 'badge-warn' : 'badge-critical'}`}>
                      {INR2.format(f.disputed_inr)}
                    </span>
                  </div>
                  <p className="finding-detail">{f.detail}</p>
                  <p className="finding-clause">&ldquo;{f.clause_text}&rdquo;</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">ML Risk Explanation (Top Drivers)</h3>
          </div>
          <div className="panel-body">
            {detail.ml.top_drivers.length === 0 ? (
              <div style={{ fontSize: 13, color: '#475569' }}>All features near clean baseline.</div>
            ) : (
              detail.ml.top_drivers.map((d) => {
                const width = Math.min(100, Math.abs(d.z_score) * 18)
                const isRisky = d.z_score > 1.2
                return (
                  <div key={d.feature} className="meter-row">
                    <div className="meter-head">
                      <span>
                        <code>{d.feature}</code>
                      </span>
                      <span style={{ color: '#475569' }}>
                        val={d.value} &middot; z={d.z_score > 0 ? `+${d.z_score}` : d.z_score}
                      </span>
                    </div>
                    <div className="meter-track">
                      <div className={`meter-fill ${isRisky ? 'danger' : ''}`} style={{ width: `${width}%` }} />
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </div>
      </div>

      {/* Dispute Memo */}
      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Grounded Dispute / Clearance Memo</h3>
          <button className="btn btn-sm" onClick={copyMemo}>
            {copied ? 'Copied!' : 'Copy Memo'}
          </button>
        </div>
        <div className="panel-body">
          <pre className="memo-box">{detail.dispute_memo.memo_text}</pre>
        </div>
      </div>
    </div>
  )
}

export default function App() {
  const [tab, setTab] = useState('overview')
  const [overview, setOverview] = useState(null)
  const [packets, setPackets] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [packetDetail, setPacketDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [filterMode, setFilterMode] = useState('all')
  const [rateCards, setRateCards] = useState([])
  const [error, setError] = useState('')

  // Live Upload state
  const [bolFile, setBolFile] = useState(null)
  const [podFile, setPodFile] = useState(null)
  const [invFile, setInvFile] = useState(null)
  const [uploadResult, setUploadResult] = useState(null)
  const [uploadBusy, setUploadBusy] = useState(false)
  const [uploadError, setUploadError] = useState('')

  useEffect(() => {
    Promise.all([
      fetch('/api/overview').then((r) => {
        if (!r.ok) throw new Error('Run python run_pipeline.py to generate artifacts first.')
        return r.json()
      }),
      fetch('/api/packets').then((r) => r.json()),
      fetch('/api/rate-cards').then((r) => r.json()),
    ])
      .then(([ov, pk, rc]) => {
        setOverview(ov)
        setPackets(pk.packets || [])
        setRateCards(rc.carriers || [])
        if (pk.packets && pk.packets.length > 0) {
          setSelectedId(pk.packets[0].shipment_id)
        }
      })
      .catch((err) => setError(err.message))
  }, [])

  useEffect(() => {
    if (!selectedId) return
    setDetailLoading(true)
    fetch(`/api/packets/${selectedId}`)
      .then((r) => r.json())
      .then((d) => setPacketDetail(d))
      .catch((err) => setError(err.message))
      .finally(() => setDetailLoading(false))
  }, [selectedId])

  const filteredPackets = useMemo(() => {
    return packets.filter((p) => {
      if (filterMode === 'flagged' && !p.hybrid_flagged) return false
      if (filterMode === 'ml_only' && !(p.ml_flagged && !p.rule_flagged)) return false
      if (filterMode === 'clean' && p.hybrid_flagged) return false
      if (!search.trim()) return true
      const q = search.toLowerCase()
      return (
        p.shipment_id.toLowerCase().includes(q) ||
        p.invoice_id.toLowerCase().includes(q) ||
        p.carrier_name.toLowerCase().includes(q) ||
        p.error_type.toLowerCase().includes(q)
      )
    })
  }, [packets, search, filterMode])

  const hybridRow = overview?.model_comparison?.find((r) => r.model.includes('Hybrid'))
  const rulesRow = overview?.model_comparison?.find((r) => r.model === 'Rules-Only')

  const handleUploadAudit = async (e) => {
    e.preventDefault()
    if (!bolFile || !podFile || !invFile) {
      setUploadError('Please select all three PDF files (BoL, POD, and Invoice).')
      return
    }
    setUploadError('')
    setUploadBusy(true)
    const form = new FormData()
    form.append('bol', bolFile)
    form.append('pod', podFile)
    form.append('invoice', invFile)

    try {
      const res = await fetch('/api/audit/upload', { method: 'POST', body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Upload audit failed.')
      setUploadResult(data)
    } catch (err) {
      setUploadError(err.message)
    } finally {
      setUploadBusy(false)
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">FG</div>
          <div>
            <div className="brand-title">FreightGuard AI</div>
            <div className="brand-sub">Freight Audit &amp; 3-Way Document Reconciliation</div>
          </div>
        </div>
        <nav className="nav-tabs">
          {[
            ['overview', 'Overview'],
            ['packets', 'Audit Explorer'],
            ['benchmarks', 'ML Benchmarks'],
            ['upload', 'Live PDF Audit'],
            ['contracts', 'Rate Cards'],
          ].map(([id, label]) => (
            <button
              key={id}
              className={`nav-tab ${tab === id ? 'active' : ''}`}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="main-content">
        {error && <div className="error-banner">{error}</div>}

        {!overview && !error && <div className="loading-state">Loading FreightGuard AI workspace&hellip;</div>}

        {/* OVERVIEW */}
        {overview && tab === 'overview' && (
          <>
            <div className="page-header">
              <div>
                <h1 className="page-title">Freight Audit Control Tower</h1>
                <p className="page-desc">
                  Hybrid deterministic contract rules + ML anomaly detection benchmarked on{' '}
                  {overview.dataset_summary.total_shipments.toLocaleString()} shipments &amp;{' '}
                  {overview.extraction_benchmark.n_pdfs} multi-document PDFs.
                </p>
              </div>
              <button className="btn btn-primary" onClick={() => setTab('packets')}>
                Inspect PDF Packets &rarr;
              </button>
            </div>

            <div className="kpi-grid">
              <div className="kpi-card accent-teal">
                <div className="kpi-label">Hybrid Recovery Rate</div>
                <div className="kpi-value">{hybridRow?.recovery_rate_pct.toFixed(1)}%</div>
                <div className="kpi-meta">
                  {INR.format(hybridRow?.recovered_inr || 0)} recovered vs. {rulesRow?.recovery_rate_pct.toFixed(1)}% rules-only
                </div>
              </div>
              <div className="kpi-card accent-navy">
                <div className="kpi-label">Hybrid F1 Score</div>
                <div className="kpi-value">{hybridRow?.f1.toFixed(4)}</div>
                <div className="kpi-meta">
                  Precision {hybridRow?.precision.toFixed(3)} &middot; Recall {hybridRow?.recall.toFixed(3)}
                </div>
              </div>
              <div className="kpi-card accent-amber">
                <div className="kpi-label">Document Extraction F1</div>
                <div className="kpi-value">{overview.extraction_benchmark.micro_f1?.toFixed(4)}</div>
                <div className="kpi-meta">
                  {overview.extraction_benchmark.n_pdfs} PDFs (BoL / POD / Invoice)
                </div>
              </div>
              <div className="kpi-card accent-red">
                <div className="kpi-label">3-Way Entity Match Rate</div>
                <div className="kpi-value">{pct(overview.matching_benchmark.full_match_rate)}</div>
                <div className="kpi-meta">
                  Carrier alias acc: {pct(overview.matching_benchmark.carrier_accuracy)}
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Hold-Out Test Set Performance (Rules vs. ML vs. Hybrid)</h2>
                <span style={{ fontSize: 12, color: '#64748b' }}>
                  Test size: {overview.dataset_summary.test_size} shipments
                </span>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Approach</th>
                      <th className="num">Precision</th>
                      <th className="num">Recall</th>
                      <th className="num">F1</th>
                      <th className="num">ROC-AUC</th>
                      <th className="num">PR-AUC</th>
                      <th className="num">Recovery %</th>
                      <th className="num">Net Savings</th>
                    </tr>
                  </thead>
                  <tbody>
                    {overview.model_comparison.map((r) => (
                      <tr key={r.model} className={r.model.includes('Hybrid') ? 'highlight-row' : ''}>
                        <td>{r.model}</td>
                        <td className="num">{r.precision.toFixed(4)}</td>
                        <td className="num">{r.recall.toFixed(4)}</td>
                        <td className="num">{r.f1.toFixed(4)}</td>
                        <td className="num">{r.roc_auc.toFixed(4)}</td>
                        <td className="num">{r.pr_auc.toFixed(4)}</td>
                        <td className="num">{r.recovery_rate_pct.toFixed(1)}%</td>
                        <td className="num">{INR.format(r.net_savings_inr)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Recall by Discrepancy Type (Why ML Matters)</h2>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Error Type</th>
                      <th className="num">Test Count</th>
                      <th className="num">Rules-Only Recall</th>
                      <th className="num">ML-Only Recall</th>
                      <th className="num">Hybrid Recall</th>
                      <th className="num">Overcharge Exposure</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(overview.per_error_type)
                      .filter(([k]) => k !== 'CLEAN')
                      .map(([k, v]) => (
                        <tr
                          key={k}
                          className={k === 'SUBTLE_MARGIN_CREEP' ? 'highlight-row' : ''}
                        >
                          <td>
                            <code>{k}</code>
                          </td>
                          <td className="num">{v.count}</td>
                          <td className="num">{pct(v.rules_recall)}</td>
                          <td className="num">{pct(v.ml_recall)}</td>
                          <td className="num">{pct(v.hybrid_recall)}</td>
                          <td className="num">{INR.format(v.total_overcharge_inr)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}

        {/* AUDIT EXPLORER */}
        {overview && tab === 'packets' && (
          <>
            <div className="page-header">
              <div>
                <h1 className="page-title">Interactive Audit Packet Explorer</h1>
                <p className="page-desc">
                  Select any shipment packet to run live PDF extraction, 3-way fuzzy matching, rules + ML scoring, and view the grounded dispute memo.
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <input
                  className="filter-input"
                  placeholder="Search ID, carrier, error..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
                <select
                  className="filter-input"
                  value={filterMode}
                  onChange={(e) => setFilterMode(e.target.value)}
                >
                  <option value="all">All ({packets.length})</option>
                  <option value="flagged">Flagged (Hybrid)</option>
                  <option value="ml_only">Caught by ML Only</option>
                  <option value="clean">Clean / Approved</option>
                </select>
              </div>
            </div>

            <div className="inspector-layout">
              <div className="panel">
                <div className="panel-header">
                  <h3 className="panel-title">PDF Packets ({filteredPackets.length})</h3>
                </div>
                <div className="packet-list">
                  {filteredPackets.map((p) => (
                    <div
                      key={p.shipment_id}
                      className={`packet-item ${selectedId === p.shipment_id ? 'active' : ''}`}
                      onClick={() => setSelectedId(p.shipment_id)}
                    >
                      <div className="packet-top">
                        <strong>{p.invoice_id}</strong>
                        <span
                          className={`badge ${
                            p.rule_flagged
                              ? 'badge-critical'
                              : p.ml_flagged
                              ? 'badge-warn'
                              : 'badge-clean'
                          }`}
                        >
                          {p.rule_flagged
                            ? 'Rule Flag'
                            : p.ml_flagged
                            ? 'ML Hold'
                            : 'Clean'}
                        </span>
                      </div>
                      <div className="packet-meta">
                        <span>{p.carrier_name}</span>
                        <span>{INR.format(p.billed_total_inr)}</span>
                      </div>
                      <div className="packet-meta" style={{ marginTop: 3 }}>
                        <span>
                          {p.origin}&rarr;{p.destination} &middot; <code>{p.error_type}</code>
                        </span>
                        <span>Risk {pct(p.ml_risk_score)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                {detailLoading ? (
                  <div className="panel">
                    <div className="loading-state">Running extraction, matching &amp; audit pipeline&hellip;</div>
                  </div>
                ) : (
                  <AuditDetailView detail={packetDetail} />
                )}
              </div>
            </div>
          </>
        )}

        {/* BENCHMARKS */}
        {overview && tab === 'benchmarks' && (
          <>
            <div className="page-header">
              <div>
                <h1 className="page-title">ML &amp; AI Benchmark Visualizations</h1>
                <p className="page-desc">
                  Publication-ready plots generated directly by <code>python run_pipeline.py</code> from the hold-out test split.
                </p>
              </div>
            </div>

            <div className="plots-grid" style={{ marginBottom: 20 }}>
              <div className="plot-card">
                <img src="/api/plots/model_comparison.png" alt="Model comparison chart" />
                <div className="plot-caption">
                  Precision, Recall, F1, and PR-AUC across deterministic rules, unsupervised Isolation Forest, Random Forest, HistGradientBoosting, and Hybrid.
                </div>
              </div>
              <div className="plot-card">
                <img src="/api/plots/error_type_recall.png" alt="Recall by discrepancy type" />
                <div className="plot-caption">
                  Hybrid (Rules + ML) closes the blind spot on <strong>SUBTLE_MARGIN_CREEP</strong> — small stacked variances under individual rule thresholds.
                </div>
              </div>
              <div className="plot-card">
                <img src="/api/plots/financial_recovery.png" alt="Financial recovery chart" />
                <div className="plot-caption">
                  Financial impact in INR Lakhs comparing recovered overcharges against missed leakage on the hold-out test set.
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Top Engineered Feature Importances (Random Forest)</h2>
              </div>
              <div className="panel-body">
                {overview.feature_importances.map((f) => (
                  <div key={f.feature} className="meter-row">
                    <div className="meter-head">
                      <code>{f.feature}</code>
                      <span>{(f.importance * 100).toFixed(2)}%</span>
                    </div>
                    <div className="meter-track">
                      <div
                        className="meter-fill"
                        style={{
                          width: `${Math.min(
                            100,
                            (f.importance / (overview.feature_importances[0]?.importance || 1)) * 100,
                          )}%`,
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {/* LIVE UPLOAD */}
        {tab === 'upload' && (
          <>
            <div className="page-header">
              <div>
                <h1 className="page-title">Live 3-Way PDF Upload &amp; Audit</h1>
                <p className="page-desc">
                  Upload any BoL, POD, and Freight Invoice PDF (try downloading one from Audit Explorer) to run the full pipeline live.
                </p>
              </div>
            </div>

            <div className="panel">
              <div className="panel-body">
                {uploadError && <div className="error-banner">{uploadError}</div>}
                <form onSubmit={handleUploadAudit}>
                  <div className="upload-grid">
                    <div className="upload-slot">
                      <label>1. Bill of Lading (BoL PDF)</label>
                      <input type="file" accept=".pdf" onChange={(e) => setBolFile(e.target.files?.[0] || null)} />
                    </div>
                    <div className="upload-slot">
                      <label>2. Proof of Delivery (POD PDF)</label>
                      <input type="file" accept=".pdf" onChange={(e) => setPodFile(e.target.files?.[0] || null)} />
                    </div>
                    <div className="upload-slot">
                      <label>3. Freight Invoice (PDF)</label>
                      <input type="file" accept=".pdf" onChange={(e) => setInvFile(e.target.files?.[0] || null)} />
                    </div>
                  </div>
                  <button className="btn btn-primary" type="submit" disabled={uploadBusy}>
                    {uploadBusy ? 'Running Audit Pipeline…' : 'Run Live 3-Way Audit'}
                  </button>
                </form>
              </div>
            </div>

            {uploadResult && <AuditDetailView detail={uploadResult} />}
          </>
        )}

        {/* CONTRACTS */}
        {tab === 'contracts' && (
          <>
            <div className="page-header">
              <div>
                <h1 className="page-title">Carrier Rate Cards &amp; Contract Clauses</h1>
                <p className="page-desc">
                  Structured contract knowledge base powering 3-way matching, deterministic rule verification, and grounded dispute memos.
                </p>
              </div>
            </div>
            <div className="plots-grid">
              {rateCards.map((c) => (
                <div key={c.carrier_id} className="panel">
                  <div className="panel-header">
                    <div>
                      <h3 className="panel-title">{c.carrier_name}</h3>
                      <div style={{ fontSize: 12, color: '#64748b' }}>
                        <code>{c.contract_id}</code> &middot; {c.lane_count} contracted lanes
                      </div>
                    </div>
                    <span className="badge badge-neutral">{c.carrier_id}</span>
                  </div>
                  <div className="panel-body">
                    <div style={{ fontSize: 12, marginBottom: 10, color: '#475569' }}>
                      <strong>Aliases:</strong> {c.aliases.join(' · ')}
                    </div>
                    <div style={{ fontSize: 12, marginBottom: 10, color: '#475569' }}>
                      <strong>Allowed Accessorials:</strong>{' '}
                      {Object.keys(c.allowed_accessorials).join(', ')}
                    </div>
                    <div style={{ fontSize: 11.5, color: '#475569' }}>
                      {Object.entries(c.clauses)
                        .slice(0, 4)
                        .map(([k, v]) => (
                          <div key={k} style={{ marginBottom: 5 }}>
                            <code>{k}</code>: {v}
                          </div>
                        ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </main>

      <footer className="footer">
        FreightGuard AI &middot; End-to-End Document AI, Entity Resolution &amp; Hybrid Anomaly Detection Portfolio Project
      </footer>
    </div>
  )
}
