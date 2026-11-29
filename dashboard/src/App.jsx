import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

const format = new Intl.NumberFormat('en-PK', { maximumFractionDigits: 0 });
const money = value => value == null ? '—' : `PKR ${format.format(value)}`;
const pct = value => value == null ? '—' : `${(value * 100).toFixed(1)}%`;
const day = value => value?.slice(0, 10);
const clock = value => value?.slice(11, 16);
const baggage = value => value === 'nil' ? 'No checked baggage' : value === 'unknown' ? 'Unknown' : value.replace('kg', ' kg');
const flagLabels = { over: 'Over market', under: 'Under market', in_line: 'In line', unbenchmarked: 'No comparable fare' };
const flightKey = row => `${row.flight_id}|${row.fare_class}`;

async function request(path, { signal, body } = {}) {
  const response = await fetch(path, body === undefined ? { signal } : {
    method: 'POST', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const result = await response.json().catch(() => null);
  if (response.ok && result !== null) return result;
  const detail = Array.isArray(result?.detail) ? result.detail.map(item => item.msg).join(' ') : result?.detail;
  const error = new Error(detail || 'The pricing service could not complete the request.');
  error.status = response.status;
  throw error;
}

function query(path, values) {
  return `${path}?${new URLSearchParams(values)}`;
}

function Notice({ children, error = false }) {
  return <p className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>{children}</p>;
}

function SortableTable({ columns, rows, rowKey, highlight = () => false }) {
  const [sort, setSort] = useState({ field: columns[0].key, descending: false });
  const ordered = useMemo(() => {
    const column = columns.find(item => item.key === sort.field);
    if (!column) return rows;
    const value = column.value || (row => row[column.key]);
    return [...rows].sort((left, right) => {
      const a = value(left);
      const b = value(right);
      if (a == null) return b == null ? 0 : 1;
      if (b == null) return -1;
      const comparison = typeof a === 'number' ? a - b : String(a).localeCompare(String(b), 'en', { numeric: true });
      return sort.descending ? -comparison : comparison;
    });
  }, [columns, rows, sort]);

  return (
    <div className="table-scroll" tabIndex="0">
      <table>
        <thead><tr>{columns.map(column => (
          <th key={column.key} scope="col" aria-sort={sort.field === column.key ? (sort.descending ? 'descending' : 'ascending') : undefined}>
            {column.sortable === false ? column.label : (
              <button type="button" className="sort" onClick={() => setSort(current => ({
                field: column.key, descending: current.field === column.key && !current.descending,
              }))}>
                {column.label} <span aria-hidden="true">{sort.field === column.key ? (sort.descending ? '↓' : '↑') : '↕'}</span>
              </button>
            )}
          </th>
        ))}</tr></thead>
        <tbody>{ordered.map(row => (
          <tr key={rowKey(row)} className={highlight(row) ? 'client-row' : undefined}>
            {columns.map(column => <td key={column.key}>{column.render ? column.render(row) : row[column.key]}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function exportRecommendations(rows, route, date) {
  const headers = ['flight_id', 'airline', 'fare_class', 'current_price_pkr', 'recommended_price_pkr', 'action', 'change_pct', 'flag', 'policy', 'reason'];
  const cell = value => {
    let text = String(value ?? '');
    if (typeof value === 'string' && /^\s*[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replaceAll('"', '""')}"`;
  };
  const csv = [headers, ...rows.map(row => [
    row.flight_id, row.airline, row.fare_class, row.current_price, row.recommended_price,
    row.action, row.change_pct, row.flag, row.policy_used, row.explanation.join(' '),
  ])].map(values => values.map(cell).join(',')).join('\r\n');
  const uri = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  const download = document.createElement('a');
  download.href = uri;
  download.download = `airlinify-${route.origin}-${route.destination}-${date}.csv`;
  download.click();
  setTimeout(() => URL.revokeObjectURL(uri), 0);
}

function DecisionDialog({ selection, onClose, onSaved }) {
  const dialog = useRef(null);
  const [analyst, setAnalyst] = useState('');
  const [note, setNote] = useState('');
  const [reason, setReason] = useState('');
  const [finalPrice, setFinalPrice] = useState(selection.row.recommended_price);
  const [problem, setProblem] = useState('');
  const [saving, setSaving] = useState(false);
  const { row, decision } = selection;
  useEffect(() => { dialog.current.showModal(); }, []);

  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setProblem('');
    try {
      const saved = await request('/decisions', { body: {
        recommendation_id: row.recommendation_id, analyst, decision,
        final_price: decision === 'edited' ? Number(finalPrice) : null,
        note: note || null, reason: decision === 'rejected' ? reason : null,
      } });
      onSaved({ ...saved, advice: row, flight: row });
    } catch (error) {
      setProblem(error.message);
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} onCancel={onClose} aria-labelledby="decision-title">
      <form onSubmit={submit} className="decision-form">
        <div><h2 id="decision-title">Record decision</h2><p>{row.flight_code} · {baggage(row.fare_class)} · {decision}</p></div>
        <label>Analyst name<input value={analyst} onChange={event => setAnalyst(event.target.value)} required maxLength={100} /></label>
        {decision === 'edited' && (
          <label>Final price (PKR)
            <input type="number" step="1" min={row.guardrails.floor} max={row.guardrails.ceiling} value={finalPrice}
              onChange={event => setFinalPrice(event.target.value)} required />
            <small>{money(row.guardrails.floor)}–{money(row.guardrails.ceiling)}</small>
          </label>
        )}
        {decision === 'rejected' && <label>Decline reason
          <select value={reason} onChange={event => setReason(event.target.value)} required>
            <option value="">Choose a reason</option>
            {['Market moved', 'Competitor promo', 'Strategic fare', 'Inventory concern', 'Other'].map(value => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>}
        <label>Note (optional)<textarea value={note} onChange={event => setNote(event.target.value)} maxLength={500} rows={2} /></label>
        {problem && <Notice error>{problem}</Notice>}
        <footer className="dialog-actions">
          <button type="button" className="button secondary" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="button" disabled={saving}>{saving ? 'Saving…' : 'Save decision'}</button>
        </footer>
      </form>
    </dialog>
  );
}

function PriceHistory({ route, date, options, selected, onSelect }) {
  const [history, setHistory] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    if (!selected || !route) return undefined;
    const controller = new AbortController();
    const [flight_id, fare_class] = selected.split('|');
    setHistory(null);
    setError('');
    request(query('/price-history', { origin: route.origin, destination: route.destination, date, flight_id, fare_class }), {
      signal: controller.signal,
    }).then(setHistory).catch(cause => { if (cause.name !== 'AbortError') setError(cause.message); });
    return () => controller.abort();
  }, [route, date, selected]);
  const numeric = history?.axis === 'days_to_departure';
  const points = history?.points.map(row => ({
    ...row, rival_range: row.rival_low == null ? null : [row.rival_low, row.rival_high],
  }));

  return (
    <section className="panel" id="history">
      <div className="panel-heading">
        <div><h2>Observed price history</h2><p>Client fare and public domestic rival range for the same baggage class.</p></div>
        {options.length > 0 && <label className="compact">Client flight and class
          <select value={selected} onChange={event => onSelect(event.target.value)}>
            {options.map(row => <option key={flightKey(row)} value={flightKey(row)}>{row.flight_code} · {clock(row.departure_dt)} · {baggage(row.fare_class)}</option>)}
          </select>
        </label>}
      </div>
      {!options.length ? <Notice>No observed client flights for the selected day.</Notice> :
        error ? <Notice error>{error}</Notice> : !points ? <Notice>Loading fare history…</Notice> :
          <div className="chart" aria-label="Client price and public rival range in PKR" role="img">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={points} margin={{ top: 14, right: 18, bottom: 12, left: 8 }}>
                <CartesianGrid stroke="#263647" strokeDasharray="3 4" vertical={false} />
                <XAxis dataKey={history.axis} type={numeric ? 'number' : 'category'} reversed={numeric}
                  domain={numeric ? ['dataMin', 'dataMax'] : undefined} tickFormatter={value => numeric ? value.toFixed(1) : value.slice(5)}
                  tick={{ fill: '#a7b7c8', fontSize: 12 }} />
                <YAxis domain={['auto', 'auto']} tickFormatter={value => format.format(value)} tick={{ fill: '#a7b7c8', fontSize: 12 }} width={62} />
                <Tooltip contentStyle={{ background: '#162433', borderColor: '#314455' }}
                  labelFormatter={value => numeric ? `${Number(value).toFixed(1)} days to departure` : value}
                  formatter={value => Array.isArray(value) ? value.map(money).join(' to ') : money(value)} />
                <Area dataKey="rival_range" name="Rival range" stroke="none" fill="#6989a6" fillOpacity={0.3} isAnimationActive={false} />
                <Line dataKey="client_price" name="Client fare" stroke="#72e6b7" strokeWidth={3} dot={{ r: 3 }} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>}
    </section>
  );
}

export default function App() {
  const [routes, setRoutes] = useState([]);
  const [client, setClient] = useState('');
  const [routeIndex, setRouteIndex] = useState(0);
  const [date, setDate] = useState('');
  const [metadata, setMetadata] = useState(null);
  const [market, setMarket] = useState([]);
  const [daily, setDaily] = useState([]);
  const [advice, setAdvice] = useState([]);
  const [decisions, setDecisions] = useState([]);
  const [selection, setSelection] = useState(null);
  const [selectedFlight, setSelectedFlight] = useState('');
  const [filter, setFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [pricing, setPricing] = useState(false);
  const [pageError, setPageError] = useState('');
  const [marketError, setMarketError] = useState(null);
  const [adviceError, setAdviceError] = useState('');
  const [auditError, setAuditError] = useState('');
  const [dataInfo, setDataInfo] = useState(null);
  const [refreshError, setRefreshError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const route = routes[routeIndex];

  async function reloadData() {
    setRefreshing(true);
    setRefreshError('');
    try {
      setDataInfo(await request('/data-info?reload=true'));
      setReloadKey(key => key + 1);
    } catch (error) {
      setRefreshError(error.message);
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    request('/data-info', { signal }).then(setDataInfo)
      .catch(error => { if (error.name !== 'AbortError') setRefreshError(error.message); });
    request('/routes', { signal }).then(data => {
      setClient(data.client_airline);
      setRoutes(data.routes);
      const first = data.routes[0];
      if (first) setDate(first.start_date <= '2026-12-05' && '2026-12-05' <= first.end_date ? '2026-12-05' : first.end_date);
      else setLoading(false);
    }).catch(error => { if (error.name !== 'AbortError') { setPageError(error.message); setLoading(false); } });
    request('/model-info', { signal }).then(setMetadata)
      .catch(error => { if (error.name !== 'AbortError') setMetadata(null); });
    request('/decisions', { signal }).then(setDecisions)
      .catch(error => { if (error.name !== 'AbortError') setAuditError(error.message); });
    return () => controller.abort();
  }, [reloadKey]);

  useEffect(() => {
    if (!route || !client) return undefined;
    const controller = new AbortController();
    const { origin, destination, start_date, end_date } = route;
    request(query('/competitors', { origin, destination, airline: client, from: start_date, to: end_date }), {
      signal: controller.signal,
    }).then(setDaily).catch(error => { if (error.name !== 'AbortError') setDaily([]); });
    return () => controller.abort();
  }, [route, client]);

  useEffect(() => {
    if (!route || !date || !client) return undefined;
    const controller = new AbortController();
    const { signal } = controller;
    const { origin, destination } = route;
    setLoading(true);
    setPricing(false);
    setMarket([]);
    setAdvice([]);
    setSelectedFlight('');
    setMarketError(null);
    setAdviceError('');
    request(query('/market-prices', { origin, destination, date }), { signal }).then(async rows => {
      if (signal.aborted) return;
      setMarket(rows);
      setLoading(false);
      const own = rows.filter(row => row.airline === client);
      setSelectedFlight(own.length ? flightKey(own[0]) : '');
      setPricing(own.length > 0);
      const outcomes = await Promise.allSettled(own.map(async row => ({
        ...row,
        ...await request('/recommend', { signal, body: {
          origin, destination, airline: client, flight_code: row.flight_code,
          departure_dt: row.departure_dt, fare_class: row.fare_class,
        } }),
      })));
      if (signal.aborted) return;
      setPricing(false);
      setAdvice(outcomes.filter(result => result.status === 'fulfilled').map(result => result.value));
      const failure = outcomes.find(result => result.status === 'rejected');
      if (failure) setAdviceError(failure.reason.message);
    }).catch(error => {
      if (error.name !== 'AbortError') {
        setMarketError(error);
        setLoading(false);
      }
    });
    return () => controller.abort();
  }, [route, date, client]);

  const summary = daily.find(item => item.date === date);
  const simulated = advice.find(row => flightKey(row) === selectedFlight) || advice[0];
  const own = date ? market.filter(row => row.airline === client) : [];
  const matches = market.filter(row => {
    const needle = filter.toLowerCase();
    return [row.airline, row.flight_code, baggage(row.fare_class)].some(value => value.toLowerCase().includes(needle));
  });
  const decided = new Map(decisions.map(row => [row.recommendation_id, row.decision]).reverse());
  const marketColumns = [
    { key: 'airline', label: 'Airline', render: row => <>{row.airline}{row.airline === client && <span className="pill client-pill">Client</span>}</> },
    { key: 'flight_code', label: 'Flight' },
    { key: 'departure_dt', label: 'Departure', render: row => clock(row.departure_dt) },
    { key: 'fare_class', label: 'Baggage', render: row => baggage(row.fare_class) },
    { key: 'price_pkr', label: 'Listed fare', render: row => money(row.price_pkr) },
    { key: 'scrape_ts', label: 'Observed (PKT)', render: row => `${day(row.scrape_ts)} ${clock(row.scrape_ts)}` },
  ];
  const adviceColumns = [
    { key: 'flight_code', label: 'Flight', render: row => <><strong>{row.flight_code}</strong><small>{clock(row.departure_dt)} · {baggage(row.fare_class)}</small></> },
    { key: 'current_price', label: 'Current', render: row => money(row.current_price) },
    { key: 'recommended_price', label: 'Recommended', render: row => <strong>{money(row.recommended_price)}</strong> },
    { key: 'change_pct', label: 'Action', render: row => <><span className={`action ${row.action}`}>{row.action}</span><small>{row.change_pct > 0 ? '+' : ''}{row.change_pct.toFixed(1)}%</small></> },
    { key: 'flag', label: 'Price position', render: row => <span className={`pill ${row.flag}`}>{flagLabels[row.flag]}</span> },
    { key: 'reason', label: 'Reason', sortable: false, render: row => <details className="reason"><summary>{row.explanation[1] || row.explanation[0]}</summary><p>{row.explanation.join(' ')}</p><small>{row.policy_used} · Floor {money(row.guardrails.floor)} · Ceiling {money(row.guardrails.ceiling)}</small></details> },
    { key: 'decision', label: 'Decision', sortable: false, render: row => <>
      {decided.has(row.recommendation_id) && <small className="saved">Saved · {decided.get(row.recommendation_id)}</small>}
      <div className="row-actions">{[['accepted', 'Accept'], ['edited', 'Edit'], ['rejected', 'Reject']].map(([decision, label]) => (
        <button type="button" key={decision} aria-label={`${label} ${row.flight_code} ${baggage(row.fare_class)}`}
          onClick={() => setSelection({ row, decision })}>{label}</button>
      ))}</div>
    </> },
  ];

  return (
    <>
      <header className="masthead">
        <div className="brand"><span className="brand-mark" aria-hidden="true">A</span><div><strong>Airlinify</strong><span>Revenue pricing</span></div></div>
        <nav aria-label="Workspace sections"><a href="#market">Market fares</a><a href="#recommendations">Recommendations</a><a href="#simulation">Simulation</a><a href="#audit">Decision log</a></nav>
        <a className="sim-badge" href="#assumptions">Demand is simulated</a>
      </header>
      <main>
        <div className="page-title"><h1>Pricing workspace</h1><p>Public market fares and advisory prices for {client || 'the client airline'}.</p></div>
        <aside className="panel data-sidebar" aria-label="Data status">
          <div className="panel-heading">
            <div><h2>Data last refreshed</h2>
              <p>{dataInfo ? `${day(dataInfo.last_refreshed)} ${clock(dataInfo.last_refreshed)} UTC · ${dataInfo.scrape_days} scrape days · ${format.format(dataInfo.rows)} rows` : 'Loading data status…'}</p>
            </div>
            <button className="button secondary" type="button" disabled={refreshing} onClick={reloadData}>Reload data</button>
          </div>
          {dataInfo?.model_stale && <Notice>Model out of date. Run <code>python scripts/refresh_data.py --retrain</code> to retrain.</Notice>}
          {refreshError && <Notice error>{refreshError}</Notice>}
        </aside>
        {pageError && <Notice error>{pageError}</Notice>}
        {!loading && !pageError && !routes.length && <Notice>No routes contain listed prices.</Notice>}
        <section className="controls" aria-label="Market selection">
          <label>Route<select value={routeIndex} disabled={!routes.length} onChange={event => {
            const index = Number(event.target.value);
            const next = routes[index];
            setRouteIndex(index);
            setDaily([]);
            if (date < next.start_date || date > next.end_date) setDate(next.end_date);
          }}>{routes.map((item, index) => <option value={index} key={`${item.origin}-${item.destination}`}>{item.origin} → {item.destination}</option>)}</select></label>
          <label>Departure date<input type="date" value={date} min={route?.start_date} max={route?.end_date} disabled={!route}
            onChange={event => setDate(event.target.value)} /></label>
          <div><span>Client airline</span><strong>{client || '—'}</strong></div>
          <div><span>Data last updated (PKT)</span><strong>{route ? `${day(route.last_scrape_time)} ${clock(route.last_scrape_time)}` : '—'}</strong></div>
        </section>
        <section className="kpis" aria-label="Market summary">
          {[
            ['Market lowest fare', money(summary?.market_lowest_pkr)],
            ['Client average fare', money(summary?.client_average_pkr)],
            ['Price index vs rival median', pct(summary?.index_vs_median)],
            ['Client flights', summary?.client_flights ?? '—'],
            ['Flights flagged', summary?.flagged_flights ?? '—'],
          ].map(([label, value]) => <div className="kpi" key={label}><span>{label}</span><strong>{value}</strong></div>)}
        </section>
        <section className="panel" id="market">
          <div className="panel-heading"><div><h2>Market fares</h2><p>Latest priced listing per flight and baggage class. {client || 'Client'} fares are highlighted.</p></div>
            <label className="compact">Filter listings<input type="search" placeholder="Airline, flight, baggage" value={filter} onChange={event => setFilter(event.target.value)} /></label>
          </div>
          {!date && route ? <Notice>Choose a departure date.</Notice> : loading ? <Notice>Loading market fares…</Notice> :
            marketError ? <Notice error={marketError.status !== 404}>{marketError.message}</Notice> :
              matches.length ? <SortableTable columns={marketColumns} rows={matches} rowKey={flightKey} highlight={row => row.airline === client} /> :
                <Notice>No listings match the filter.</Notice>}
        </section>
        <section className="panel" id="recommendations">
          <div className="panel-heading"><div><h2>Advisory recommendations</h2><p>Rules use the public domestic rival median and model-based guardrails. Analysts record each decision.</p></div>
            <button type="button" className="button secondary" disabled={!date || !advice.length} onClick={() => exportRecommendations(advice, route, date)}>Export CSV</button>
          </div>
          {adviceError && <Notice error>{adviceError}</Notice>}
          {!date && route ? <Notice>Choose a departure date.</Notice> : loading || pricing ? <Notice>Preparing recommendations…</Notice> :
            advice.length ? <SortableTable columns={adviceColumns} rows={advice} rowKey={flightKey} /> :
              <Notice>No client recommendations for the selected day.</Notice>}
        </section>
        <PriceHistory route={route} date={date} options={own} selected={selectedFlight} onSelect={setSelectedFlight} />
        <section id="simulation" className="panel">
          <h2>Simulated revenue comparison</h2>
          {simulated?.expected_revenue.is_simulated ? (
            <p>{simulated.flight_code} · {baggage(simulated.fare_class)} · Simulated current revenue {money(simulated.expected_revenue.current)} · Simulated recommended revenue {money(simulated.expected_revenue.recommended)}</p>
          ) : <Notice>Select a client flight with a recommendation to see simulated revenue.</Notice>}
        </section>
        <details className="panel collapsible"><summary>Price index by departure date</summary>
          {daily.length ? <SortableTable rowKey={row => row.date} rows={daily} columns={[
            { key: 'date', label: 'Departure date' },
            { key: 'index_vs_lowest', label: 'Index vs lowest', render: row => pct(row.index_vs_lowest) },
            { key: 'index_vs_median', label: 'Index vs median', render: row => pct(row.index_vs_median) },
            { key: 'index_vs_mean', label: 'Index vs mean', render: row => pct(row.index_vs_mean) },
            { key: 'flagged_flights', label: 'Flagged flights' },
          ]} /> : <Notice>No dated rival comparisons available.</Notice>}
        </details>
        <details id="audit" className="panel collapsible"><summary>Decision log</summary>
          {auditError ? <Notice error>{auditError}</Notice> : decisions.length ? <SortableTable rowKey={row => row.id} rows={decisions} columns={[
            { key: 'decided_at', label: 'Recorded (UTC)', render: row => `${day(row.decided_at)} ${clock(row.decided_at)}` },
            { key: 'analyst', label: 'Analyst' },
            { key: 'flight', label: 'Flight', value: row => row.flight.flight_code, render: row => row.flight.flight_code },
            { key: 'decision', label: 'Decision' },
            { key: 'final_price', label: 'Final price', render: row => money(row.final_price) },
            { key: 'note', label: 'Note', render: row => row.note || '—' },
          ]} /> : <Notice>No analyst decisions recorded yet.</Notice>}
        </details>
        <section id="assumptions" className="panel assumptions">
          <h2>Demand assumptions</h2>
          <p>The workbooks contain public listings. Every simulator setting below is hypothetical. Simulated rivals follow the model fare plus seeded noise.</p>
          {metadata && <dl>{Object.entries(metadata.simulator.assumptions).map(([key, value]) => (
            <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{String(value).replaceAll('_', ' ')}</dd></div>
          ))}</dl>}
        </section>
      </main>
      {selection && <DecisionDialog selection={selection} onClose={() => setSelection(null)} onSaved={entry => {
        setDecisions(current => [entry, ...current]);
        setSelection(null);
      }} />}
    </>
  );
}
