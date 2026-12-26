import { useEffect, useMemo, useState } from 'react'
import DriverApp from './DriverApp.jsx'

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

const CITY_NAMES = {
  INNSA: 'Mumbai (Nhava Sheva)',
  INMAA: 'Chennai',
  INDEL: 'Delhi',
  INBLR: 'Bengaluru',
  INCCU: 'Kolkata',
  INHYD: 'Hyderabad',
  INPNQ: 'Pune',
  INAMD: 'Ahmedabad',
}

const CITY_SHORT = {
  INNSA: 'Mumbai',
  INMAA: 'Chennai',
  INDEL: 'Delhi',
  INBLR: 'Bengaluru',
  INCCU: 'Kolkata',
  INHYD: 'Hyderabad',
  INPNQ: 'Pune',
  INAMD: 'Ahmedabad',
}

const MODE_LABELS = {
  FTL: 'Full Truck',
  LTL: 'Shared Truck',
  'Container-20ft': '20ft Container',
  'Container-40ft': '40ft Container',
  'Cold-Chain': 'Cold-Chain Truck',
}

const cityName = (code) => CITY_NAMES[code] || code || 'Unknown'
const cityShort = (code) => CITY_SHORT[code] || code || 'Unknown'
const modeLabel = (m) => MODE_LABELS[m] || m

const FINDING_SIMPLE_TEXT = {
  DUPLICATE_INVOICE: 'This shipment was already billed before using the same pickup receipt. Do not pay it twice.',
  RATE_OVERCHARGE: 'The carrier charged a higher base route price than agreed in your contract.',
  FSC_DRIFT: 'The fuel charge added to this bill is higher than the agreed fuel rate in your contract.',
  WEIGHT_INFLATION: 'The carrier billed for a heavier weight than what was verified at pickup.',
  PHANTOM_DETENTION: 'The carrier charged for more waiting hours than the delivery gate log shows.',
  QTY_MISMATCH: 'Fewer cartons arrived at delivery than were shipped, so you should pay less.',
  UNCONTRACTED_ACCESSORIAL: 'An extra fee was added that is not listed as approved in your contract.',
}

const ERROR_LABELS = {
  CLEAN: {
    name: 'No Problem (Correct Bill)',
    hint: 'Matches the contract and delivery receipt.',
  },
  RATE_OVERCHARGE: {
    name: 'Higher Base Price',
    hint: 'Carrier charged more than the agreed route price.',
  },
  FSC_DRIFT: {
    name: 'Extra Fuel Charge',
    hint: 'Fuel surcharge % is higher than agreed in the contract.',
  },
  WEIGHT_INFLATION: {
    name: 'Inflated Weight',
    hint: 'Billed weight is higher than the pickup receipt weight.',
  },
  DUPLICATE_INVOICE: {
    name: 'Duplicate Bill',
    hint: 'Same shipment billed twice with a changed invoice number.',
  },
  PHANTOM_DETENTION: {
    name: 'Wrong Waiting-Time Fee',
    hint: 'Extra truck waiting hours do not match delivery gate times.',
  },
  QTY_MISMATCH: {
    name: 'Missing or Damaged Cartons',
    hint: 'Fewer cartons arrived than shipped, but full price was billed.',
  },
  UNCONTRACTED_ACCESSORIAL: {
    name: 'Unapproved Extra Fee',
    hint: 'An extra fee was added that is not allowed in the contract.',
  },
  SUBTLE_MARGIN_CREEP: {
    name: 'Hidden Combined Overcharges',
    hint: 'Small extra amounts added across several lines so normal checks miss them.',
  },
}

const CHECK_LABELS = {
  bol_ref_match: 'Pickup receipt number matches',
  pod_ref_match: 'Delivery receipt number matches',
  carrier_match: 'Same shipping company across files',
  lane_match: 'Same pickup & delivery route',
  contract_found: 'Agreed contract price list found',
}

const REASON_LABELS = {
  total_vs_core_expected_ratio: 'Total bill vs. expected price',
  stacked_variance_index: 'Combined small extra amounts',
  is_duplicate_ref: 'Duplicate shipment reference',
  qty_shortage_ratio: 'Missing cartons at delivery',
  base_rate_diff_pct: 'Base price above contract',
  fsc_diff_pp: 'Fuel charge above contract',
  uncontracted_acc_flag: 'Unapproved extra fee included',
  excess_det_hrs: 'Extra waiting hours billed',
  weight_diff_pct: 'Weight higher than pickup slip',
  accessorial_to_base_ratio: 'Size of extra service fee',
  rate_per_km_inr: 'Price per kilometer',
  det_over_base_ratio: 'Waiting fee vs. base price',
}

const friendlyError = (code) => ERROR_LABELS[code]?.name || code.replaceAll('_', ' ')

const riskLabel = (score) => {
  const s = Number(score || 0)
  if (s >= 0.7) return { text: 'High', cls: 'badge-critical' }
  if (s >= 0.4) return { text: 'Medium', cls: 'badge-warn' }
  return { text: 'Low', cls: 'badge-clean' }
}

const formatDriverValue = (feature, value) => {
  const v = Number(value || 0)
  if (feature === 'is_duplicate_ref' || feature === 'uncontracted_acc_flag') {
    return v >= 0.5 ? 'Yes' : 'No'
  }
  if (feature.includes('ratio') || feature.includes('diff_pct')) {
    return `${v >= 0 ? '+' : ''}${(v * 100).toFixed(1)}%`
  }
  if (feature === 'fsc_diff_pp') {
    return `${v >= 0 ? '+' : ''}${v.toFixed(2)} pts`
  }
  if (feature === 'excess_det_hrs') {
    return `${v >= 0 ? '+' : ''}${v.toFixed(1)} hrs`
  }
  if (feature === 'rate_per_km_inr') {
    return `${INR.format(v)}/km`
  }
  return v.toFixed(2)
}

const Icon = ({ path, size = 16 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {path}
  </svg>
)

const ICONS = {
  doc: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/></>,
  link: <><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></>,
  shield: <><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></>,
  mail: <><rect x="2" y="4" width="20" height="16" rx="2"/><polyline points="22,6 12,13 2,6"/></>,
  download: <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></>,
  copy: <><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></>,
  upload: <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></>,
  rupee: <><path d="M6 3h12"/><path d="M6 8h12"/><path d="m6 13 8.5 8"/><path d="M6 13h3"/><path d="M9 13c6.667 0 6.667-10 0-10"/></>,
  check: <><polyline points="20 6 9 17 4 12"/></>,
  alert: <><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></>,
  arrow: <><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></>,
}

function StatusBadge({ status, flagged }) {
  if (status === 'DISPUTE_OPENED') return <span className="badge badge-critical">Overcharge Found</span>
  if (status === 'MANUAL_REVIEW_ML') return <span className="badge badge-warn">Needs Closer Check</span>
  if (status === 'APPROVED') return <span className="badge badge-clean">Approved to Pay</span>
  return flagged ? (
    <span className="badge badge-critical">Check Needed</span>
  ) : (
    <span className="badge badge-clean">Looks Good</span>
  )
}

function AuditDetailView({ detail }) {
  const [copied, setCopied] = useState(false)
  const [pdfBusy, setPdfBusy] = useState(false)
  if (!detail) return null

  const risk = riskLabel(detail.ml.risk_score)
  const copyMemo = async () => {
    await navigator.clipboard.writeText(detail.dispute_memo.memo_text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  const downloadPdf = async () => {
    setPdfBusy(true)
    try {
      const res = await fetch('/api/audit/dispute-pdf', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          record: detail.record,
          dispute_memo: detail.dispute_memo,
          rules: detail.rules,
        }),
      })
      if (!res.ok) throw new Error('Could not generate PDF.')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Dispute_${detail.invoice_id || 'letter'}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      alert(err.message || 'Failed to download PDF.')
    } finally {
      setPdfBusy(false)
    }
  }

  return (
    <div>
      {/* Plain-English Summary Card */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">
              Bill {detail.invoice_id} &middot; {detail.record.carrier_name}
            </h3>
            <div className="route-bar">
              <span className="route-chip">
                <strong>From:</strong> {cityName(detail.record.origin)}
              </span>
              <span className="route-arrow">&rarr;</span>
              <span className="route-chip">
                <strong>To:</strong> {cityName(detail.record.destination)}
              </span>
              <span style={{ color: '#64748b', fontSize: 12 }}>
                &middot; {modeLabel(detail.record.mode)} &middot; Contract {detail.record.contract_id}
              </span>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <StatusBadge status={detail.status} flagged={detail.hybrid_flagged} />
            {detail.ground_truth_label && (
              <span className="badge badge-neutral">
                Sample case: {friendlyError(detail.ground_truth_label)}
              </span>
            )}
          </div>
        </div>
        <div className="panel-body">
          <div className="kpi-grid" style={{ marginBottom: 14 }}>
            <div className="kpi-card accent-navy">
              <div className="kpi-label">Amount Billed</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {INR2.format(detail.record.billed_total_inr)}
              </div>
              <div className="kpi-meta">Agreed base price: {INR.format(detail.record.contract_base_inr)}</div>
            </div>
            <div className="kpi-card accent-red">
              <div className="kpi-label">Suggested Deduction</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {INR2.format(detail.rules.total_disputed_inr)}
              </div>
              <div className="kpi-meta">
                {detail.rules.finding_count === 0
                  ? 'No direct contract rule broken'
                  : `${detail.rules.finding_count} billing problem(s) found`}
              </div>
            </div>
            <div className="kpi-card accent-amber">
              <div className="kpi-label">Overcharge Risk</div>
              <div className="kpi-value" style={{ fontSize: 20, display: 'flex', alignItems: 'center', gap: 8 }}>
                {risk.text} <span className={`badge ${risk.cls}`}>{pct(detail.ml.risk_score)}</span>
              </div>
              <div className="kpi-meta">Based on comparison with normal bills</div>
            </div>
            <div className="kpi-card accent-teal">
              <div className="kpi-label">Document Match</div>
              <div className="kpi-value" style={{ fontSize: 20 }}>
                {detail.matching.matched ? 'Matched' : 'Mismatch'}
              </div>
              <div className="kpi-meta">Confidence: {pct(detail.matching.match_confidence)}</div>
            </div>
          </div>

          {detail.pdf_urls && (
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <span style={{ fontSize: 12, color: '#64748b', marginRight: 4 }}>Open original files:</span>
              <a className="btn btn-sm" href={detail.pdf_urls.bol} target="_blank" rel="noreferrer">
                Pickup Receipt (BoL)
              </a>
              <a className="btn btn-sm" href={detail.pdf_urls.pod} target="_blank" rel="noreferrer">
                Delivery Receipt (POD)
              </a>
              <a className="btn btn-sm" href={detail.pdf_urls.invoice} target="_blank" rel="noreferrer">
                Shipping Bill (Invoice)
              </a>
            </div>
          )}
        </div>
      </div>

      {/* Document Matching Check */}
      <div className="panel">
        <div className="panel-header">
          <h3 className="panel-title">Do All 3 Documents Match the Contract?</h3>
          <span style={{ fontSize: 12, color: '#64748b' }}>
            Reading accuracy: BoL {pct(detail.extraction.bol.mean_confidence)} &middot; POD{' '}
            {pct(detail.extraction.pod.mean_confidence)} &middot; Bill{' '}
            {pct(detail.extraction.invoice.mean_confidence)}
          </span>
        </div>
        <div className="panel-body">
          <div className="check-grid" style={{ marginBottom: 12 }}>
            {Object.entries(detail.matching.checks).map(([key, ok]) => (
              <div key={key} className="check-pill">
                <span>{CHECK_LABELS[key] || key.replaceAll('_', ' ')}</span>
                <span className={`badge ${ok ? 'badge-clean' : 'badge-critical'}`}>
                  {ok ? 'YES' : 'NO'}
                </span>
              </div>
            ))}
          </div>
          <div style={{ fontSize: 12.5, color: '#475569', display: 'flex', gap: 18, flexWrap: 'wrap' }}>
            <span>
              <strong>Name matched:</strong> &ldquo;{detail.matching.entity_resolution.carrier.raw}&rdquo; &rarr;{' '}
              <strong>{detail.record.carrier_name}</strong>
            </span>
            <span>
              <strong>From (Pickup):</strong> {cityName(detail.matching.entity_resolution.origin.hub_code)}
              {detail.matching.entity_resolution.origin.raw !== cityName(detail.matching.entity_resolution.origin.hub_code) && (
                <span style={{ color: '#64748b' }}> (written on bill as &ldquo;{detail.matching.entity_resolution.origin.raw}&rdquo;)</span>
              )}
            </span>
            <span>
              <strong>To (Delivery):</strong> {cityName(detail.matching.entity_resolution.destination.hub_code)}
              {detail.matching.entity_resolution.destination.raw !== cityName(detail.matching.entity_resolution.destination.hub_code) && (
                <span style={{ color: '#64748b' }}> (written on bill as &ldquo;{detail.matching.entity_resolution.destination.raw}&rdquo;)</span>
              )}
            </span>
          </div>
        </div>
      </div>

      {/* Billing Problems + Why It Was Flagged */}
      <div className="two-col">
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Billing Problems Found</h3>
          </div>
          <div className="panel-body">
            {detail.rules.findings.length === 0 ? (
              <div style={{ fontSize: 13, color: '#475569', lineHeight: 1.5 }}>
                {detail.ml.ml_flagged ? (
                  <>
                    No single contract limit was broken, <strong>but FreightGuard noticed several small extra amounts stacked together.</strong>
                    <div style={{ marginTop: 6, color: '#b45309', fontWeight: 600 }}>
                      Recommendation: Review this bill carefully before paying.
                    </div>
                  </>
                ) : (
                  'Everything matches the contract price list and delivery receipt. Safe to approve for payment.'
                )}
              </div>
            ) : (
              detail.rules.findings.map((f, i) => (
                <div key={i} className={`finding-card ${f.severity}`}>
                  <div className="finding-head">
                    <strong>{friendlyError(f.category)}</strong>
                    <span className={`badge ${f.severity === 'MEDIUM' ? 'badge-warn' : 'badge-critical'}`}>
                      Overcharged {INR2.format(f.disputed_inr)}
                    </span>
                  </div>
                  <p className="finding-detail">
                    {FINDING_SIMPLE_TEXT[f.category] || f.detail}
                  </p>
                  <div className="finding-compare">
                    <div className="compare-box">
                      <div className="compare-label">Should Be</div>
                      <div className="compare-val">{INR2.format(f.expected_inr)}</div>
                    </div>
                    <div className="compare-box">
                      <div className="compare-label">Carrier Billed</div>
                      <div className="compare-val">{INR2.format(f.billed_inr)}</div>
                    </div>
                    <div className="compare-box diff">
                      <div className="compare-label">Ask Back</div>
                      <div className="compare-val">{INR2.format(f.disputed_inr)}</div>
                    </div>
                  </div>
                  <p className="finding-detail" style={{ fontSize: 12, color: '#475569' }}>
                    <strong>Proof from files:</strong> {f.detail}
                  </p>
                  <p className="finding-clause">Contract rule: {f.clause_text}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Why This Bill Was Flagged</h3>
          </div>
          <div className="panel-body">
            <div style={{ fontSize: 12, color: '#64748b', marginBottom: 12 }}>
              Compares key numbers on this bill against typical error-free shipments.
            </div>
            {detail.ml.top_drivers.length === 0 ? (
              <div style={{ fontSize: 13, color: '#475569' }}>All numbers look completely normal.</div>
            ) : (
              detail.ml.top_drivers.map((d) => {
                const width = Math.min(100, Math.abs(d.z_score) * 18)
                const isHigh = d.z_score > 1.2
                return (
                  <div key={d.feature} className="meter-row">
                    <div className="reason-row">
                      <span>
                        <strong>{REASON_LABELS[d.feature] || d.feature}</strong>
                      </span>
                      <span className={`badge ${isHigh ? 'badge-critical' : 'badge-neutral'}`}>
                        {formatDriverValue(d.feature, d.value)} &middot; {isHigh ? 'Unusual' : 'Normal'}
                      </span>
                    </div>
                    <div className="meter-track">
                      <div className={`meter-fill ${isHigh ? 'danger' : ''}`} style={{ width: `${width}%` }} />
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </div>
      </div>

      {/* Ready-to-Send Letter */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">
              {detail.status === 'APPROVED' ? 'Payment Approval Note' : 'Ready-to-Send Dispute Letter'}
            </h3>
            <div style={{ fontSize: 12, color: '#64748b' }}>
              Every amount and contract rule below comes directly from the attached documents.
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn btn-sm" onClick={copyMemo}>
              <Icon path={copied ? ICONS.check : ICONS.copy} size={14} />
              {copied ? 'Copied!' : 'Copy Letter'}
            </button>
            <button className="btn btn-sm btn-primary" onClick={downloadPdf} disabled={pdfBusy}>
              <Icon path={ICONS.download} size={14} />
              {pdfBusy ? 'Preparing PDF…' : 'Download PDF'}
            </button>
          </div>
        </div>
        <div className="panel-body">
          <pre className="memo-box">{detail.dispute_memo.memo_text}</pre>
        </div>
      </div>
    </div>
  )
}

export default function App() {
  const [driverMode, setDriverMode] = useState(
    () => typeof window !== 'undefined' && window.innerWidth <= 768,
  )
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
      fetch('/api/overview').then(async (r) => {
        if (!r.ok) throw new Error(`Overview error (${r.status}): ${await r.text()}`)
        return r.json()
      }),
      fetch('/api/packets').then(async (r) => {
        if (!r.ok) throw new Error(`Packets error (${r.status}): ${await r.text()}`)
        return r.json()
      }),
      fetch('/api/rate-cards').then(async (r) => {
        if (!r.ok) throw new Error(`Contracts error (${r.status}): ${await r.text()}`)
        return r.json()
      }),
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
      if (filterMode === 'hidden' && !(p.ml_flagged && !p.rule_flagged)) return false
      if (filterMode === 'clean' && p.hybrid_flagged) return false
      if (!search.trim()) return true
      const q = search.toLowerCase()
      return (
        p.shipment_id.toLowerCase().includes(q) ||
        p.invoice_id.toLowerCase().includes(q) ||
        p.carrier_name.toLowerCase().includes(q) ||
        friendlyError(p.error_type).toLowerCase().includes(q)
      )
    })
  }, [packets, search, filterMode])

  const smartRow = overview?.model_comparison?.find((r) => r.model.includes('Hybrid'))
  const rulesRow = overview?.model_comparison?.find((r) => r.model === 'Rules-Only')

  const handleUploadAudit = async (e) => {
    e.preventDefault()
    if (!bolFile || !podFile || !invFile) {
      setUploadError('Please choose all three PDF files: Pickup Receipt, Delivery Receipt, and Shipping Bill.')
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
      if (!res.ok) throw new Error(data.detail || 'Could not check uploaded PDFs.')
      setUploadResult(data)
    } catch (err) {
      setUploadError(err.message)
    } finally {
      setUploadBusy(false)
    }
  }

  if (driverMode) {
    return (
      <DriverApp
        packets={packets}
        onSwitchToDesktop={() => setDriverMode(false)}
      />
    )
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand" onClick={() => setTab('overview')}>
          <img src="/logo.svg" alt="FreightGuard Logo" className="brand-logo-img" />
          <div>
            <div className="brand-title">
              Freight<span>Guard</span>
            </div>
            <div className="brand-sub">Automated Shipping Bill Checker</div>
          </div>
        </div>
        <div className="topbar-right">
          <nav className="nav-tabs">
            {[
              ['overview', 'Overview'],
              ['packets', 'Audit Explorer'],
              ['benchmarks', 'Test Results'],
              ['upload', 'Check Your PDFs'],
              ['contracts', 'Contracts'],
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
          <button
            className="driver-switch-btn"
            onClick={() => setDriverMode(true)}
            title="Open mobile driver app view"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <rect x="6" y="2" width="12" height="20" rx="2" />
              <line x1="12" y1="18" x2="12.01" y2="18" />
            </svg>
            Driver App
          </button>
          <span className="status-pill">
            <span className="status-dot" />
            System Ready
          </span>
        </div>
      </header>

      <main className="main-content">
        {error && <div className="error-banner">{error}</div>}

        {!overview && !error && <div className="loading-state">Loading FreightGuard dashboard&hellip;</div>}

        {/* OVERVIEW */}
        {overview && tab === 'overview' && (
          <div className="page-anim">
            <div className="hero-card">
              <div className="hero-left">
                <div className="hero-eyebrow">
                  <Icon path={ICONS.shield} size={13} />
                  Smart Freight Bill Protection
                </div>
                <h1>
                  Stop Overpaying on <span>Shipping Bills</span>
                </h1>
                <p>
                  When a trucking company sends a bill, mistakes often hide inside PDFs — wrong
                  prices, duplicate invoices, inflated weights, or extra waiting fees. FreightGuard
                  reads your documents, checks them against your contract, and prepares a dispute
                  letter PDF in seconds.
                </p>
                <div className="hero-actions">
                  <button className="btn btn-hero-light" onClick={() => setTab('packets')}>
                    Try Sample Shipments
                    <Icon path={ICONS.arrow} size={15} />
                  </button>
                  <button className="btn btn-hero-outline" onClick={() => setTab('upload')}>
                    <Icon path={ICONS.upload} size={15} />
                    Upload Your PDFs
                  </button>
                </div>
              </div>

              <div className="hero-preview">
                <div className="preview-top">
                  <span>Example Bill Caught</span>
                  <span className="preview-badge">Overcharge Found</span>
                </div>
                <div className="preview-title">Wrong Waiting-Time Fee</div>
                <div className="preview-route">
                  From: Mumbai &rarr; To: Delhi &middot; Signed delivery log checked
                </div>
                <div className="preview-stats">
                  <div className="preview-stat">
                    <div className="preview-stat-label">Should Be</div>
                    <div className="preview-stat-val">₹850</div>
                  </div>
                  <div className="preview-stat">
                    <div className="preview-stat-label">Billed</div>
                    <div className="preview-stat-val">₹5,100</div>
                  </div>
                  <div className="preview-stat saved">
                    <div className="preview-stat-label">Saved</div>
                    <div className="preview-stat-val">₹4,250</div>
                  </div>
                </div>
              </div>
            </div>

            <div className="steps-grid">
              <div className="step-card">
                <div className="step-head">
                  <span className="step-icon blue"><Icon path={ICONS.doc} size={18} /></span>
                  <span className="step-num">Step 1</span>
                </div>
                <h3 className="step-title">Read the 3 PDFs</h3>
                <p className="step-desc">
                  Opens the Pickup Receipt (BoL), Delivery Receipt (POD), and Shipping Bill (Invoice)
                  to pull out prices, weights, and waiting hours.
                </p>
              </div>
              <div className="step-card">
                <div className="step-head">
                  <span className="step-icon"><Icon path={ICONS.link} size={18} /></span>
                  <span className="step-num">Step 2</span>
                </div>
                <h3 className="step-title">Match to Your Contract</h3>
                <p className="step-desc">
                  Connects the right route and company even when names are spelled differently (like
                  &ldquo;JNPT Nhava Sheva&rdquo; vs. &ldquo;Mumbai&rdquo;).
                </p>
              </div>
              <div className="step-card">
                <div className="step-head">
                  <span className="step-icon amber"><Icon path={ICONS.alert} size={18} /></span>
                  <span className="step-num">Step 3</span>
                </div>
                <h3 className="step-title">Spot Billing Mistakes</h3>
                <p className="step-desc">
                  Checks 7 contract rules and also flags sneaky small overcharges stacked across
                  multiple lines that normal checks miss.
                </p>
              </div>
              <div className="step-card">
                <div className="step-head">
                  <span className="step-icon red"><Icon path={ICONS.mail} size={18} /></span>
                  <span className="step-num">Step 4</span>
                </div>
                <h3 className="step-title">Download Dispute Letter</h3>
                <p className="step-desc">
                  Prepares a clear, ready-to-send PDF letter showing what was billed, what was agreed,
                  and exactly how much to ask back.
                </p>
              </div>
            </div>

            <div className="kpi-grid">
              <div className="kpi-card accent-teal">
                <div className="kpi-top">
                  <div className="kpi-label">Overcharges Caught</div>
                  <span className="kpi-icon-dot"><Icon path={ICONS.shield} size={15} /></span>
                </div>
                <div className="kpi-value">{smartRow?.recovery_rate_pct.toFixed(1)}%</div>
                <div className="kpi-meta">
                  Of all extra charges in {overview.dataset_summary.test_size} test bills
                </div>
              </div>
              <div className="kpi-card accent-navy">
                <div className="kpi-top">
                  <div className="kpi-label">Money Saved (Test Set)</div>
                  <span className="kpi-icon-dot"><Icon path={ICONS.rupee} size={15} /></span>
                </div>
                <div className="kpi-value">{INR.format(smartRow?.recovered_inr || 0)}</div>
                <div className="kpi-meta">
                  Standard checks saved {INR.format(rulesRow?.recovered_inr || 0)}
                </div>
              </div>
              <div className="kpi-card accent-amber">
                <div className="kpi-top">
                  <div className="kpi-label">PDF Reading Accuracy</div>
                  <span className="kpi-icon-dot"><Icon path={ICONS.doc} size={15} /></span>
                </div>
                <div className="kpi-value">{pct(overview.extraction_benchmark.micro_f1)}</div>
                <div className="kpi-meta">
                  Tested on {overview.extraction_benchmark.n_pdfs} sample PDF documents
                </div>
              </div>
              <div className="kpi-card accent-red">
                <div className="kpi-top">
                  <div className="kpi-label">Documents Matched</div>
                  <span className="kpi-icon-dot"><Icon path={ICONS.check} size={15} /></span>
                </div>
                <div className="kpi-value">{pct(overview.matching_benchmark.full_match_rate)}</div>
                <div className="kpi-meta">
                  Even with different carrier &amp; port names
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <h2 className="panel-title">Standard Checks vs. FreightGuard Smart Audit</h2>
                  <div style={{ fontSize: 12, color: '#64748b' }}>
                    Tested on {overview.dataset_summary.test_size} unseen sample shipments ({INR.format(smartRow?.total_leakage_inr || 0)} in overcharges)
                  </div>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Checking Method</th>
                      <th className="num">Mistakes Found</th>
                      <th className="num">False Alarms</th>
                      <th className="num">Money Saved</th>
                      <th className="num">Money Missed</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>
                        <strong>Standard Rule Checks</strong>
                        <div style={{ fontSize: 12, color: '#64748b' }}>Checks each contract rule one by one</div>
                      </td>
                      <td className="num">{rulesRow?.tp} / {(rulesRow?.tp || 0) + (rulesRow?.fn || 0)}</td>
                      <td className="num">{rulesRow?.fp}</td>
                      <td className="num">{INR.format(rulesRow?.recovered_inr || 0)}</td>
                      <td className="num" style={{ color: '#b91c1c' }}>
                        {INR.format(rulesRow?.missed_leakage_inr || 0)}
                      </td>
                    </tr>
                    <tr className="highlight-row">
                      <td>
                        <strong>FreightGuard Smart Audit</strong>
                        <div style={{ fontSize: 12, color: '#115e59', fontWeight: 400 }}>
                          Contract rules + pattern check for hidden extra fees
                        </div>
                      </td>
                      <td className="num">{smartRow?.tp} / {(smartRow?.tp || 0) + (smartRow?.fn || 0)}</td>
                      <td className="num">{smartRow?.fp}</td>
                      <td className="num">{INR.format(smartRow?.recovered_inr || 0)}</td>
                      <td className="num" style={{ color: '#0f766e' }}>
                        {INR.format(smartRow?.missed_leakage_inr || 0)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Types of Billing Mistakes We Catch</h2>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Billing Mistake</th>
                      <th>What Happened</th>
                      <th className="num">Standard Checks</th>
                      <th className="num">FreightGuard</th>
                      <th className="num">Extra Money Billed</th>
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
                            <strong>{friendlyError(k)}</strong>
                          </td>
                          <td style={{ color: '#475569' }}>{ERROR_LABELS[k]?.hint}</td>
                          <td className="num">{pct(v.rules_recall)}</td>
                          <td className="num">{pct(v.hybrid_recall)}</td>
                          <td className="num">{INR.format(v.total_overcharge_inr)}</td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* AUDIT EXPLORER */}
        {overview && tab === 'packets' && (
          <div className="page-anim">
            <div className="page-header">
              <div>
                <h1 className="page-title">Sample Shipment Audit Explorer</h1>
                <p className="page-desc">
                  Pick any shipment on the left to see its PDFs, matching checks, billing problems, and dispute letter on the right.
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <input
                  className="filter-input"
                  placeholder="Search bill, company, or mistake..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
                <select
                  className="filter-input"
                  value={filterMode}
                  onChange={(e) => setFilterMode(e.target.value)}
                >
                  <option value="all">All Shipments ({packets.length})</option>
                  <option value="flagged">Needs Attention</option>
                  <option value="hidden">Hidden Combined Overcharges Only</option>
                  <option value="clean">Approved / OK</option>
                </select>
              </div>
            </div>

            <div className="helper-banner">
              <strong>How to use this page:</strong> Click any bill in the list to run a live check on its 3 PDF documents.
              Look for <strong>&ldquo;Needs Closer Check&rdquo;</strong> badges — those are subtle extra charges that standard rules would miss.
            </div>

            <div className="inspector-layout">
              <div className="panel">
                <div className="panel-header">
                  <h3 className="panel-title">Shipments ({filteredPackets.length})</h3>
                </div>
                <div className="packet-list">
                  {filteredPackets.map((p) => {
                    const risk = riskLabel(p.ml_risk_score)
                    return (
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
                              ? 'Overcharge Found'
                              : p.ml_flagged
                              ? 'Check Closely'
                              : 'Looks Good'}
                          </span>
                        </div>
                        <div className="packet-meta">
                          <span>{p.carrier_name}</span>
                          <span>{INR.format(p.billed_total_inr)}</span>
                        </div>
                        <div className="packet-meta" style={{ marginTop: 3 }}>
                          <span>
                            <strong>From:</strong> {cityShort(p.origin)} &rarr; <strong>To:</strong> {cityShort(p.destination)}
                          </span>
                          <span>Risk: {risk.text}</span>
                        </div>
                        <div className="packet-meta" style={{ marginTop: 2 }}>
                          <span>{friendlyError(p.error_type)}</span>
                          <span>{modeLabel(p.mode)}</span>
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>

              <div>
                {detailLoading ? (
                  <div className="panel">
                    <div className="loading-state">Checking documents, matching contract, and preparing report&hellip;</div>
                  </div>
                ) : (
                  <AuditDetailView detail={packetDetail} />
                )}
              </div>
            </div>
          </div>
        )}

        {/* TEST RESULTS */}
        {overview && tab === 'benchmarks' && (
          <div className="page-anim">
            <div className="page-header">
              <div>
                <h1 className="page-title">Test Results &amp; Visual Charts</h1>
                <p className="page-desc">
                  Summary of how well FreightGuard caught billing errors and saved money across {overview.dataset_summary.test_size} unseen sample shipments.
                </p>
              </div>
            </div>

            <div className="plots-grid" style={{ marginBottom: 20 }}>
              <div className="plot-card">
                <img src="/api/plots/error_type_recall.png" alt="Mistakes caught by type" />
                <div className="plot-caption">
                  FreightGuard catches <strong>Hidden Combined Overcharges</strong> that slip past standard rule checks.
                </div>
              </div>
              <div className="plot-card">
                <img src="/api/plots/financial_recovery.png" alt="Money saved vs missed" />
                <div className="plot-caption">
                  Comparison of money recovered versus money missed on the unseen test bills (in ₹ Lakhs).
                </div>
              </div>
              <div className="plot-card">
                <img src="/api/plots/model_comparison.png" alt="Accuracy comparison" />
                <div className="plot-caption">
                  Overall checking performance across standard rules and automated pattern-checking methods.
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <h2 className="panel-title">Strongest Clues Used to Spot Billing Errors</h2>
              </div>
              <div className="panel-body">
                {overview.feature_importances.map((f) => (
                  <div key={f.feature} className="meter-row">
                    <div className="meter-head">
                      <strong>{REASON_LABELS[f.feature] || f.feature}</strong>
                      <span>{(f.importance * 100).toFixed(1)}% weight</span>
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
          </div>
        )}

        {/* CHECK YOUR PDFS */}
        {tab === 'upload' && (
          <div className="page-anim">
            <div className="page-header">
              <div>
                <h1 className="page-title">Check Your Own Shipping PDFs</h1>
                <p className="page-desc">
                  Upload a Pickup Receipt, Delivery Receipt, and Shipping Bill to test them right now. You can also download sample PDFs from the Audit Explorer tab.
                </p>
              </div>
            </div>

            <div className="panel">
              <div className="panel-body">
                {uploadError && <div className="error-banner">{uploadError}</div>}
                <form onSubmit={handleUploadAudit}>
                  <div className="upload-grid">
                    <div className={`upload-slot ${bolFile ? 'has-file' : ''}`}>
                      <label>
                        <Icon path={bolFile ? ICONS.check : ICONS.doc} size={15} />
                        1. Pickup Receipt (BoL PDF)
                      </label>
                      <input type="file" accept=".pdf" onChange={(e) => setBolFile(e.target.files?.[0] || null)} />
                      {bolFile && <div className="upload-picked">Selected: {bolFile.name}</div>}
                    </div>
                    <div className={`upload-slot ${podFile ? 'has-file' : ''}`}>
                      <label>
                        <Icon path={podFile ? ICONS.check : ICONS.doc} size={15} />
                        2. Delivery Receipt (POD PDF)
                      </label>
                      <input type="file" accept=".pdf" onChange={(e) => setPodFile(e.target.files?.[0] || null)} />
                      {podFile && <div className="upload-picked">Selected: {podFile.name}</div>}
                    </div>
                    <div className={`upload-slot ${invFile ? 'has-file' : ''}`}>
                      <label>
                        <Icon path={invFile ? ICONS.check : ICONS.doc} size={15} />
                        3. Shipping Bill (Invoice PDF)
                      </label>
                      <input type="file" accept=".pdf" onChange={(e) => setInvFile(e.target.files?.[0] || null)} />
                      {invFile && <div className="upload-picked">Selected: {invFile.name}</div>}
                    </div>
                  </div>
                  <button className="btn btn-primary" type="submit" disabled={uploadBusy}>
                    <Icon path={ICONS.upload} size={15} />
                    {uploadBusy ? 'Checking documents…' : 'Check These 3 PDFs'}
                  </button>
                </form>
              </div>
            </div>

            {uploadResult && <AuditDetailView detail={uploadResult} />}
          </div>
        )}

        {/* CONTRACTS */}
        {tab === 'contracts' && (
          <div className="page-anim">
            <div className="page-header">
              <div>
                <h1 className="page-title">Agreed Carrier Contracts</h1>
                <p className="page-desc">
                  These are the price lists, accepted company names, allowed extra fees, and rules used to check every bill.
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
                        Contract <code>{c.contract_id}</code> &middot; {c.lane_count} agreed routes
                      </div>
                    </div>
                    <span className="badge badge-neutral">{c.carrier_id}</span>
                  </div>
                  <div className="panel-body">
                    <div style={{ fontSize: 12.5, marginBottom: 10, color: '#475569' }}>
                      <strong>Also appears on bills as:</strong> {c.aliases.join(' · ')}
                    </div>
                    <div style={{ fontSize: 12.5, marginBottom: 10, color: '#475569' }}>
                      <strong>Approved extra fees:</strong>{' '}
                      {Object.keys(c.allowed_accessorials).join(', ')}
                    </div>
                    <div style={{ fontSize: 12, color: '#475569', lineHeight: 1.5 }}>
                      {Object.entries(c.clauses)
                        .slice(0, 4)
                        .map(([k, v]) => (
                          <div key={k} style={{ marginBottom: 6 }}>
                            <strong>{k.replace('_', ' ')}:</strong> {v}
                          </div>
                        ))}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      <footer className="footer">
        <img src="/logo.svg" alt="FreightGuard" />
        <strong>FreightGuard</strong> &middot; Automated Shipping Bill Checker &amp; Dispute Protection &middot; Sample data shown for demonstration
      </footer>
    </div>
  )
}
