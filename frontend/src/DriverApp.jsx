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

const FRIENDLY_ISSUE = {
  CLEAN: 'All Good',
  RATE_OVERCHARGE: 'Higher Base Price',
  FSC_DRIFT: 'Extra Fuel Charge',
  WEIGHT_INFLATION: 'Inflated Weight',
  DUPLICATE_INVOICE: 'Duplicate Bill',
  PHANTOM_DETENTION: 'Wrong Waiting Fee',
  QTY_MISMATCH: 'Missing Cartons',
  UNCONTRACTED_ACCESSORIAL: 'Unapproved Extra Fee',
  SUBTLE_MARGIN_CREEP: 'Hidden Small Overcharges',
}

const DIcon = ({ d, size = 22 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2.1"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {d}
  </svg>
)

const DI = {
  home: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 10v10h14V10" />
    </>
  ),
  upload: (
    <>
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="17 8 12 3 7 8" />
      <line x1="12" y1="3" x2="12" y2="15" />
    </>
  ),
  truck: (
    <>
      <rect x="1" y="5" width="14" height="11" rx="2" />
      <path d="M15 9h4l3 3v4h-7V9z" />
      <circle cx="5.5" cy="18" r="2" />
      <circle cx="18.5" cy="18" r="2" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <polyline points="12 7 12 12 15.5 14" />
    </>
  ),
  check: <polyline points="20 6 9 17 4 12" />,
  alert: (
    <>
      <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </>
  ),
  download: (
    <>
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="7 10 12 15 17 10" />
      <line x1="12" y1="15" x2="12" y2="3" />
    </>
  ),
  share: (
    <>
      <circle cx="18" cy="5" r="3" />
      <circle cx="6" cy="12" r="3" />
      <circle cx="18" cy="19" r="3" />
      <line x1="8.6" y1="13.5" x2="15.4" y2="17.5" />
      <line x1="15.4" y1="6.5" x2="8.6" y2="10.5" />
    </>
  ),
  back: (
    <>
      <line x1="19" y1="12" x2="5" y2="12" />
      <polyline points="12 19 5 12 12 5" />
    </>
  ),
  desktop: (
    <>
      <rect x="2" y="3" width="20" height="14" rx="2" />
      <line x1="8" y1="21" x2="16" y2="21" />
      <line x1="12" y1="17" x2="12" y2="21" />
    </>
  ),
  install: (
    <>
      <rect x="6" y="2" width="12" height="20" rx="2" />
      <line x1="12" y1="18" x2="12.01" y2="18" />
    </>
  ),
}

const city = (code) => CITY_SHORT[code] || code || 'Unknown'

function formatNowTime() {
  const now = new Date()
  const hh = String(now.getHours()).padStart(2, '0')
  const mm = String(now.getMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}

function DriverVerdictCard({ detail, onBack }) {
  const [pdfBusy, setPdfBusy] = useState(false)
  const [shareNote, setShareNote] = useState('')
  if (!detail) return null

  const isApproved = detail.status === 'APPROVED'
  const isHold = detail.status === 'MANUAL_REVIEW_ML'

  const handleDownloadPdf = async () => {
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
      if (!res.ok) throw new Error('Could not create PDF')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `Dispute_${detail.invoice_id || 'bill'}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch {
      alert('Failed to download PDF. Please try again.')
    } finally {
      setPdfBusy(false)
    }
  }

  const handleShare = async () => {
    const text =
      `${detail.dispute_memo.subject}\n` +
      `From: ${city(detail.record.origin)} -> To: ${city(detail.record.destination)}\n` +
      `Billed: ${INR2.format(detail.record.billed_total_inr)}\n` +
      `Ask Back: ${INR2.format(detail.rules.total_disputed_inr)}\n\n` +
      detail.dispute_memo.memo_text
    if (navigator.share) {
      try {
        await navigator.share({ title: `FreightGuard — ${detail.invoice_id}`, text })
        return
      } catch {
        // user cancelled or unavailable -> fallback to copy
      }
    }
    try {
      await navigator.clipboard.writeText(text)
      setShareNote('Copied! Ready to paste in WhatsApp or Email.')
      setTimeout(() => setShareNote(''), 2500)
    } catch {
      setShareNote('Copy unavailable on this browser.')
    }
  }

  return (
    <div className="driver-stack">
      {onBack && (
        <button className="driver-back-btn" onClick={onBack}>
          <DIcon d={DI.back} size={18} />
          Back to My Trips
        </button>
      )}

      <div className={`driver-verdict ${isApproved ? 'ok' : isHold ? 'warn' : 'bad'}`}>
        <div className="driver-verdict-icon">
          <DIcon d={isApproved ? DI.check : DI.alert} size={28} />
        </div>
        <div>
          <div className="driver-verdict-title">
            {isApproved ? 'Approved to Pay' : isHold ? 'Needs Closer Check' : 'Overcharge Found'}
          </div>
          <div className="driver-verdict-sub">
            Bill {detail.invoice_id} &middot; From {city(detail.record.origin)} to {city(detail.record.destination)}
          </div>
        </div>
      </div>

      <div className="driver-money-grid">
        <div className="driver-money-box">
          <span>Billed</span>
          <strong>{INR.format(detail.record.billed_total_inr)}</strong>
        </div>
        <div className={`driver-money-box ${detail.rules.total_disputed_inr > 0 ? 'accent' : ''}`}>
          <span>Ask Back</span>
          <strong>{INR.format(detail.rules.total_disputed_inr)}</strong>
        </div>
      </div>

      <div className="driver-card">
        <h3 className="driver-card-title">What Was Found</h3>
        {detail.rules.findings.length === 0 ? (
          <p className="driver-muted" style={{ margin: 0 }}>
            {isHold
              ? 'Several small extra amounts were stacked together. Ask your manager to check before paying.'
              : 'Everything matches the pickup receipt, delivery receipt, and contract price.'}
          </p>
        ) : (
          detail.rules.findings.map((f, idx) => (
            <div key={idx} className="driver-issue-row">
              <div>
                <strong>{FRIENDLY_ISSUE[f.category] || f.category}</strong>
                <div className="driver-muted">
                  Should be {INR.format(f.expected_inr)} &middot; Billed {INR.format(f.billed_inr)}
                </div>
              </div>
              <span className="badge badge-critical">+{INR.format(f.disputed_inr)}</span>
            </div>
          ))
        )}
      </div>

      <div className="driver-action-stack">
        <button className="driver-big-btn primary" onClick={handleDownloadPdf} disabled={pdfBusy}>
          <DIcon d={DI.download} size={20} />
          {pdfBusy ? 'Preparing PDF…' : 'Download Dispute PDF'}
        </button>
        <button className="driver-big-btn secondary" onClick={handleShare}>
          <DIcon d={DI.share} size={20} />
          Share to WhatsApp / Email
        </button>
        {shareNote && <div className="driver-toast">{shareNote}</div>}
      </div>

      {detail.pdf_urls && (
        <div className="driver-card">
          <h3 className="driver-card-title">Open Original Trip Files</h3>
          <div className="driver-file-links">
            <a href={detail.pdf_urls.bol} target="_blank" rel="noreferrer">Pickup Receipt (BoL)</a>
            <a href={detail.pdf_urls.pod} target="_blank" rel="noreferrer">Delivery Receipt (POD)</a>
            <a href={detail.pdf_urls.invoice} target="_blank" rel="noreferrer">Shipping Bill (Invoice)</a>
          </div>
        </div>
      )}
    </div>
  )
}

export default function DriverApp({ packets = [], onSwitchToDesktop }) {
  const [nav, setNav] = useState('home')
  const [tripFilter, setTripFilter] = useState('all')
  const [selectedDetail, setSelectedDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)

  // Install-to-home-screen prompt
  const [installPrompt, setInstallPrompt] = useState(null)

  // Upload check state
  const [bolFile, setBolFile] = useState(null)
  const [podFile, setPodFile] = useState(null)
  const [invFile, setInvFile] = useState(null)
  const [uploadBusy, setUploadBusy] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [uploadResult, setUploadResult] = useState(null)

  // Driver Dock Waiting-Time Calculator (works 100% offline!)
  const [truckType, setTruckType] = useState('regular')
  const [gateIn, setGateIn] = useState('09:00')
  const [gateOut, setGateOut] = useState('15:30')
  const [loadedQty, setLoadedQty] = useState('50')
  const [receivedQty, setReceivedQty] = useState('50')

  useEffect(() => {
    const handler = (e) => {
      e.preventDefault()
      setInstallPrompt(e)
    }
    window.addEventListener('beforeinstallprompt', handler)
    return () => window.removeEventListener('beforeinstallprompt', handler)
  }, [])

  const handleInstall = async () => {
    if (!installPrompt) return
    installPrompt.prompt()
    await installPrompt.userChoice.catch(() => {})
    setInstallPrompt(null)
  }

  const flaggedCount = useMemo(() => packets.filter((p) => p.hybrid_flagged).length, [packets])
  const totalSaved = useMemo(
    () => packets.reduce((sum, p) => sum + Number(p.disputed_inr || 0), 0),
    [packets],
  )

  const visibleTrips = useMemo(() => {
    return packets.filter((p) => {
      if (tripFilter === 'issues') return p.hybrid_flagged
      if (tripFilter === 'ok') return !p.hybrid_flagged
      return true
    })
  }, [packets, tripFilter])

  const openTrip = async (shipmentId) => {
    setNav('trips')
    setDetailLoading(true)
    setSelectedDetail(null)
    try {
      const res = await fetch(`/api/packets/${shipmentId}`)
      const data = await res.json()
      setSelectedDetail(data)
    } catch {
      alert('Could not load trip details.')
    } finally {
      setDetailLoading(false)
    }
  }

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!bolFile || !podFile || !invFile) {
      setUploadError('Please pick all 3 PDF files first.')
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
      if (!res.ok) throw new Error(data.detail || 'Check failed.')
      setUploadResult(data)
    } catch (err) {
      setUploadError(err.message)
    } finally {
      setUploadBusy(false)
    }
  }

  // Dock Timer math
  const dockCalc = useMemo(() => {
    const [inH, inM] = (gateIn || '0:0').split(':').map(Number)
    const [outH, outM] = (gateOut || '0:0').split(':').map(Number)
    let diffMins = (outH * 60 + outM) - (inH * 60 + inM)
    if (diffMins < 0) diffMins += 24 * 60 // overnight unloading
    const waitHrs = diffMins / 60
    const freeHrs = truckType === 'cold' ? 2 : 4
    const rate = truckType === 'cold' ? 1450 : 850
    const extraHrs = Math.max(0, waitHrs - freeHrs)
    const expectedFee = extraHrs * rate
    const loaded = Math.max(0, Number(loadedQty || 0))
    const received = Math.max(0, Number(receivedQty || 0))
    const missing = Math.max(0, loaded - received)
    return { waitHrs, freeHrs, rate, extraHrs, expectedFee, missing }
  }, [truckType, gateIn, gateOut, loadedQty, receivedQty])

  return (
    <div className="driver-shell">
      <header className="driver-topbar">
        <div className="driver-brand">
          <img src="/logo.svg" alt="FreightGuard" />
          <div>
            <div className="driver-brand-name">
              Freight<span>Guard</span>
            </div>
            <div className="driver-brand-sub">Driver App</div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {installPrompt && (
            <button className="driver-top-btn install" onClick={handleInstall}>
              <DIcon d={DI.install} size={15} />
              Install
            </button>
          )}
          <button className="driver-top-btn" onClick={onSwitchToDesktop}>
            <DIcon d={DI.desktop} size={15} />
            Desktop
          </button>
        </div>
      </header>

      <main className="driver-main">
        {/* HOME */}
        {nav === 'home' && (
          <div className="driver-stack page-anim">
            <div className="driver-hero">
              <h1>Simple Trip &amp; Bill Check</h1>
              <p>Check your shipping bills, calculate waiting-time fees at the warehouse, and share dispute letters in one tap.</p>
            </div>

            <div className="driver-money-grid">
              <div className="driver-money-box">
                <span>Trips With Issues</span>
                <strong>{flaggedCount}</strong>
              </div>
              <div className="driver-money-box accent">
                <span>Money Flagged</span>
                <strong>{INR.format(totalSaved)}</strong>
              </div>
            </div>

            <div className="driver-quick-grid">
              <button className="driver-quick-card teal" onClick={() => setNav('check')}>
                <span className="driver-quick-icon"><DIcon d={DI.upload} size={24} /></span>
                <strong>Check Bill PDFs</strong>
                <span>Upload 3 trip files</span>
              </button>
              <button className="driver-quick-card navy" onClick={() => setNav('timer')}>
                <span className="driver-quick-icon"><DIcon d={DI.clock} size={24} /></span>
                <strong>Waiting Fee</strong>
                <span>Dock timer tool</span>
              </button>
              <button className="driver-quick-card amber" onClick={() => { setTripFilter('issues'); setSelectedDetail(null); setNav('trips') }}>
                <span className="driver-quick-icon"><DIcon d={DI.alert} size={24} /></span>
                <strong>Flagged Trips</strong>
                <span>{flaggedCount} need review</span>
              </button>
              <button className="driver-quick-card slate" onClick={() => { setTripFilter('all'); setSelectedDetail(null); setNav('trips') }}>
                <span className="driver-quick-icon"><DIcon d={DI.truck} size={24} /></span>
                <strong>All My Trips</strong>
                <span>{packets.length} sample trips</span>
              </button>
            </div>

            <div className="driver-card">
              <h3 className="driver-card-title">Recent Trips Needing Attention</h3>
              {packets.filter((p) => p.hybrid_flagged).slice(0, 3).map((p) => (
                <button
                  key={p.shipment_id}
                  className="driver-trip-row"
                  onClick={() => openTrip(p.shipment_id)}
                >
                  <div style={{ textAlign: 'left' }}>
                    <strong>{city(p.origin)} &rarr; {city(p.destination)}</strong>
                    <div className="driver-muted">{p.invoice_id} &middot; {FRIENDLY_ISSUE[p.error_type] || p.error_type}</div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div style={{ fontWeight: 800, color: '#0f172a' }}>{INR.format(p.billed_total_inr)}</div>
                    <span className="badge badge-critical">Check</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {/* CHECK BILL (UPLOAD 3 PDFs) */}
        {nav === 'check' && (
          <div className="driver-stack page-anim">
            {uploadResult ? (
              <DriverVerdictCard detail={uploadResult} onBack={() => setUploadResult(null)} />
            ) : (
              <>
                <h2 className="driver-section-title">Check 3 Shipping PDFs</h2>
                <p className="driver-muted" style={{ margin: '-6px 0 4px' }}>
                  Tap each big box below to pick your trip PDFs from your phone.
                </p>
                {uploadError && <div className="error-banner" style={{ marginBottom: 0 }}>{uploadError}</div>}

                <form onSubmit={handleUpload} className="driver-stack">
                  <label className={`driver-upload-tile ${bolFile ? 'picked' : ''}`}>
                    <span className="driver-upload-badge">{bolFile ? '✓' : '1'}</span>
                    <div className="driver-upload-text">
                      <strong>Pickup Receipt (BoL PDF)</strong>
                      <span>{bolFile ? bolFile.name : 'Tap to choose file'}</span>
                    </div>
                    <input type="file" accept=".pdf" onChange={(e) => setBolFile(e.target.files?.[0] || null)} />
                  </label>

                  <label className={`driver-upload-tile ${podFile ? 'picked' : ''}`}>
                    <span className="driver-upload-badge">{podFile ? '✓' : '2'}</span>
                    <div className="driver-upload-text">
                      <strong>Delivery Receipt (POD PDF)</strong>
                      <span>{podFile ? podFile.name : 'Tap to choose file'}</span>
                    </div>
                    <input type="file" accept=".pdf" onChange={(e) => setPodFile(e.target.files?.[0] || null)} />
                  </label>

                  <label className={`driver-upload-tile ${invFile ? 'picked' : ''}`}>
                    <span className="driver-upload-badge">{invFile ? '✓' : '3'}</span>
                    <div className="driver-upload-text">
                      <strong>Shipping Bill (Invoice PDF)</strong>
                      <span>{invFile ? invFile.name : 'Tap to choose file'}</span>
                    </div>
                    <input type="file" accept=".pdf" onChange={(e) => setInvFile(e.target.files?.[0] || null)} />
                  </label>

                  <button type="submit" className="driver-big-btn primary" disabled={uploadBusy}>
                    <DIcon d={DI.upload} size={20} />
                    {uploadBusy ? 'Checking your bill…' : 'Check My Bill Now'}
                  </button>
                </form>
              </>
            )}
          </div>
        )}

        {/* MY TRIPS */}
        {nav === 'trips' && (
          <div className="driver-stack page-anim">
            {detailLoading ? (
              <div className="loading-state">Loading trip details&hellip;</div>
            ) : selectedDetail ? (
              <DriverVerdictCard detail={selectedDetail} onBack={() => setSelectedDetail(null)} />
            ) : (
              <>
                <h2 className="driver-section-title">My Trips ({visibleTrips.length})</h2>
                <div className="driver-chip-row">
                  {[
                    ['all', 'All'],
                    ['issues', `Issues (${flaggedCount})`],
                    ['ok', 'Approved'],
                  ].map(([id, label]) => (
                    <button
                      key={id}
                      className={`driver-chip ${tripFilter === id ? 'active' : ''}`}
                      onClick={() => setTripFilter(id)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {visibleTrips.map((p) => (
                  <button
                    key={p.shipment_id}
                    className="driver-trip-card"
                    onClick={() => openTrip(p.shipment_id)}
                  >
                    <div className="driver-trip-head">
                      <strong>{city(p.origin)} &rarr; {city(p.destination)}</strong>
                      <span
                        className={`badge ${
                          p.rule_flagged
                            ? 'badge-critical'
                            : p.ml_flagged
                            ? 'badge-warn'
                            : 'badge-clean'
                        }`}
                      >
                        {p.rule_flagged ? 'Overcharge' : p.ml_flagged ? 'Check' : 'OK'}
                      </span>
                    </div>
                    <div className="driver-trip-sub">
                      <span>{p.carrier_name} &middot; {p.invoice_id}</span>
                      <strong>{INR.format(p.billed_total_inr)}</strong>
                    </div>
                    <div className="driver-trip-foot">
                      <span>{FRIENDLY_ISSUE[p.error_type] || p.error_type}</span>
                      <span>Tap for details &rarr;</span>
                    </div>
                  </button>
                ))}
              </>
            )}
          </div>
        )}

        {/* DOCK WAITING-TIME CALCULATOR (WORKS OFFLINE!) */}
        {nav === 'timer' && (
          <div className="driver-stack page-anim">
            <h2 className="driver-section-title">Dock Waiting-Time Calculator</h2>
            <p className="driver-muted" style={{ margin: '-6px 0 4px' }}>
              Check your fair waiting fee and carton count before leaving the warehouse. Works offline.
            </p>

            <div className="driver-card driver-form">
              <div className="driver-field">
                <label>Truck Type</label>
                <div className="driver-chip-row">
                  <button
                    type="button"
                    className={`driver-chip ${truckType === 'regular' ? 'active' : ''}`}
                    onClick={() => setTruckType('regular')}
                  >
                    Regular Truck (4 free hrs)
                  </button>
                  <button
                    type="button"
                    className={`driver-chip ${truckType === 'cold' ? 'active' : ''}`}
                    onClick={() => setTruckType('cold')}
                  >
                    Cold-Chain (2 free hrs)
                  </button>
                </div>
              </div>

              <div className="driver-two-fields">
                <div className="driver-field">
                  <label>Gate-In Time</label>
                  <input type="time" value={gateIn} onChange={(e) => setGateIn(e.target.value)} />
                  <button type="button" className="driver-now-btn" onClick={() => setGateIn(formatNowTime())}>
                    Set to Now
                  </button>
                </div>
                <div className="driver-field">
                  <label>Gate-Out Time</label>
                  <input type="time" value={gateOut} onChange={(e) => setGateOut(e.target.value)} />
                  <button type="button" className="driver-now-btn" onClick={() => setGateOut(formatNowTime())}>
                    Set to Now
                  </button>
                </div>
              </div>

              <div className="driver-two-fields">
                <div className="driver-field">
                  <label>Cartons Loaded</label>
                  <input
                    type="number"
                    min="0"
                    inputMode="numeric"
                    value={loadedQty}
                    onChange={(e) => setLoadedQty(e.target.value)}
                  />
                </div>
                <div className="driver-field">
                  <label>Cartons Received</label>
                  <input
                    type="number"
                    min="0"
                    inputMode="numeric"
                    value={receivedQty}
                    onChange={(e) => setReceivedQty(e.target.value)}
                  />
                </div>
              </div>
            </div>

            <div className="driver-result-panel">
              <div className="driver-result-row">
                <span>Total Wait Time</span>
                <strong>{dockCalc.waitHrs.toFixed(1)} hrs</strong>
              </div>
              <div className="driver-result-row">
                <span>Free Allowed Hours</span>
                <strong>{dockCalc.freeHrs} hrs</strong>
              </div>
              <div className="driver-result-row">
                <span>Billable Extra Hours</span>
                <strong>{dockCalc.extraHrs.toFixed(1)} hrs &times; ₹{dockCalc.rate}</strong>
              </div>
              <div className="driver-result-total">
                <span>Fair Waiting Fee</span>
                <strong>{INR.format(dockCalc.expectedFee)}</strong>
              </div>
              {dockCalc.missing > 0 ? (
                <div className="driver-shortage-alert">
                  <strong>{dockCalc.missing} missing carton(s)!</strong> Write this shortage clearly on the signed POD before leaving.
                </div>
              ) : (
                <div className="driver-ok-alert">
                  Carton count matches pickup. Take a clear photo of the signed POD for your records.
                </div>
              )}
            </div>
          </div>
        )}
      </main>

      {/* Thumb-friendly fixed bottom tab bar */}
      <nav className="driver-bottom-nav" aria-label="Driver navigation">
        {[
          ['home', 'Home', DI.home],
          ['check', 'Check Bill', DI.upload],
          ['trips', 'My Trips', DI.truck],
          ['timer', 'Dock Timer', DI.clock],
        ].map(([id, label, iconPath]) => (
          <button
            key={id}
            className={`driver-tab ${nav === id ? 'active' : ''}`}
            onClick={() => {
              setNav(id)
              if (id === 'trips') setSelectedDetail(null)
            }}
          >
            <DIcon d={iconPath} size={22} />
            <span>{label}</span>
          </button>
        ))}
      </nav>
    </div>
  )
}
