import { useEffect, useState } from 'react';
import { ArrowRight, Info, Plane, Sparkles } from 'lucide-react';
import {
  Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import './PricePrediction.css';

const demoFlight = {
  airline: 'Airblue',
  baggage_tier: '20kg',
  departure_date: '2026-12-21',
  departure_time: '19:30',
  snapshot: '2026-11-26T12:00',
};
const defaultAssumptions = { base_demand: 160, elasticity: 1.5, capacity: 120, lead_time_decay: 0.02 };
const sliders = [
  { field: 'base_demand', label: 'Base simulated demand', min: 0, max: 500, step: 1 },
  { field: 'elasticity', label: 'Price elasticity', min: 0, max: 5, step: 0.1 },
  { field: 'capacity', label: 'Simulated capacity', min: 0, max: 500, step: 1 },
  { field: 'lead_time_decay', label: 'Lead-time decay per day', min: -0.1, max: 0.1, step: 0.01 },
];
const whole = new Intl.NumberFormat('en-PK');
const decimal = new Intl.NumberFormat('en-PK', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const pkr = value => `PKR ${whole.format(value)}`;
const baggage = tier => tier === '0kg' ? 'No checked baggage' : tier.replace('kg', ' kg');

async function requestJson(path, init) {
  const response = await fetch(path, init);
  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;
  const detail = data?.detail;
  if (Array.isArray(detail)) {
    throw new Error(detail.map(item => `${item.loc.slice(1).join('.')}: ${item.msg}`).join(' '));
  }
  throw new Error(detail || 'The fare API is unavailable. Check that FastAPI is running.');
}

function postJson(path, data) {
  return requestJson(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
}

function FareHistory({ history, error }) {
  const points = history?.by_day.map(row => ({
    ...row, middle: [row.q1_pkr, row.q3_pkr],
  }));

  return (
    <section className="card airlinify-section" id="history">
      <h2 className="card-title">Observed fares</h2>
      {error ? <p className="airlinify-error" role="alert">{error}</p> : !history ? (
        <p className="page-subtitle">Loading fare history…</p>
      ) : !points.length ? (
        <p className="page-subtitle">No listed fares for this airline and baggage tier.</p>
      ) : (
        <>
          <p className="page-subtitle">
            {whole.format(history.observations)} listings across all snapshots. Median and middle 50% in PKR by days to departure.
          </p>
          <div className="history-chart" role="img" aria-label="Observed fare median and middle 50 percent by days to departure">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={points} margin={{ top: 8, right: 16, bottom: 25, left: 6 }}>
                <CartesianGrid stroke="#334155" strokeDasharray="3 5" vertical={false} />
                <XAxis
                  dataKey="days_to_departure" type="number" domain={['dataMin', 'dataMax']} reversed
                  tick={{ fill: '#cbd5e1', fontSize: 12 }} allowDecimals={false}
                  label={{ value: 'Days to departure', position: 'insideBottom', offset: -14, fill: '#cbd5e1' }}
                />
                <YAxis domain={['auto', 'auto']} tickFormatter={value => whole.format(value)} tick={{ fill: '#cbd5e1', fontSize: 12 }} />
                <Tooltip
                  labelFormatter={days => `${days} days to departure`}
                  formatter={value => Array.isArray(value) ? value.map(pkr).join(' – ') : pkr(value)}
                  contentStyle={{ background: '#0f172a', borderColor: '#475569', color: '#f1f5f9' }}
                />
                <Area dataKey="middle" name="Middle 50%" stroke="none" fill="#60a5fa" fillOpacity={0.25} isAnimationActive={false} />
                <Line dataKey="median_pkr" name="Median" stroke="#93c5fd" strokeWidth={2.5} dot={{ r: 2 }} isAnimationActive={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </>
      )}
    </section>
  );
}

export default function PricePrediction() {
  const [form, setForm] = useState(demoFlight);
  const [options, setOptions] = useState(null);
  const [optionsError, setOptionsError] = useState('');
  const [history, setHistory] = useState(null);
  const [historyError, setHistoryError] = useState('');
  const [estimate, setEstimate] = useState(null);
  const [recommendation, setRecommendation] = useState(null);
  const [assumptions, setAssumptions] = useState(defaultAssumptions);
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    requestJson('/fare-options', { signal: controller.signal })
      .then(data => {
        const airline = data[demoFlight.airline] ? demoFlight.airline : Object.keys(data)[0];
        const tiers = data[airline];
        setForm(previous => ({
          ...previous, airline, baggage_tier: tiers.includes(demoFlight.baggage_tier) ? demoFlight.baggage_tier : tiers[0],
        }));
        setOptions(data);
      })
      .catch(cause => { if (cause.name !== 'AbortError') setOptionsError(cause.message); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!options) return undefined;
    const controller = new AbortController();
    setHistory(null);
    setHistoryError('');
    const query = new URLSearchParams({ airline: form.airline, baggage_tier: form.baggage_tier });
    requestJson(`/fare-history?${query}`, { signal: controller.signal })
      .then(setHistory)
      .catch(cause => { if (cause.name !== 'AbortError') setHistoryError(cause.message); });
    return () => controller.abort();
  }, [options, form.airline, form.baggage_tier]);

  function changeFlight(event) {
    const { name, value } = event.target;
    setForm(previous => ({
      ...previous,
      [name]: value,
      ...(name === 'airline' ? { baggage_tier: options[value][0] } : {}),
    }));
    setEstimate(null);
    setRecommendation(null);
    setError('');
  }

  async function estimateFare(event) {
    event.preventDefault();
    setPending('estimate');
    setError('');
    setEstimate(null);
    setRecommendation(null);
    try {
      const result = await postJson('/predict', { ...form, snapshot: form.snapshot || null });
      setEstimate(result);
      const scenario = await postJson('/recommend', {
        ...form, snapshot: result.snapshot_datetime, simulated_demand: assumptions,
      });
      setRecommendation(scenario);
    } catch (cause) {
      setError(cause.message);
    } finally {
      setPending('');
    }
  }

  async function simulatePrice() {
    setPending('simulation');
    setError('');
    setRecommendation(null);
    try {
      const result = await postJson('/recommend', {
        ...form, snapshot: estimate.snapshot_datetime, simulated_demand: assumptions,
      });
      setRecommendation(result);
    } catch (cause) {
      setError(cause.message);
    } finally {
      setPending('');
    }
  }

  return (
    <div className="price-prediction">
      <header id="estimate" className="airlinify-section">
        <h1 className="page-title">Price Prediction</h1>
        <p className="page-subtitle">Islamabad (ISB) → Karachi (KHI) · One-way domestic fares</p>
      </header>
      <div className="prediction-grid grid grid-cols-2">
        <section className="card prediction-form-card">
          <h2 className="card-title">Flight details</h2>
          <form className="prediction-form" onSubmit={estimateFare}>
            <fieldset className="prediction-fields" disabled={!options || Boolean(pending)}>
              <label className="form-group">
                <span className="form-label"><Plane size={16} aria-hidden="true" /> Airline</span>
                <select name="airline" className="select" value={form.airline} onChange={changeFlight}>
                  {Object.keys(options || { [form.airline]: [] }).map(airline => (
                    <option key={airline}>{airline}</option>
                  ))}
                </select>
              </label>
              <label className="form-group">
                <span className="form-label">Checked baggage</span>
                <select name="baggage_tier" className="select" value={form.baggage_tier} onChange={changeFlight}>
                  {(options?.[form.airline] || [form.baggage_tier]).map(tier => (
                    <option key={tier} value={tier}>{baggage(tier)}</option>
                  ))}
                </select>
              </label>
              <div className="form-row">
                <label className="form-group">
                  <span className="form-label">Departure date</span>
                  <input className="input" type="date" name="departure_date" value={form.departure_date} onChange={changeFlight} required />
                </label>
                <label className="form-group">
                  <span className="form-label">Departure time (PKT)</span>
                  <input className="input" type="time" name="departure_time" value={form.departure_time} onChange={changeFlight} required />
                </label>
              </div>
              <label className="form-group">
                <span className="form-label">Snapshot (PKT)</span>
                <input className="input" type="datetime-local" name="snapshot" value={form.snapshot} onChange={changeFlight} />
                <span className="field-hint">Leave blank to use current Pakistan time.</span>
              </label>
              <button className="btn btn-primary" type="submit">
                <Sparkles size={16} aria-hidden="true" />
                {pending === 'estimate' ? 'Estimating…' : 'Estimate fare'}
              </button>
            </fieldset>
          </form>
          {optionsError && <p className="airlinify-error" role="alert">{optionsError}</p>}
        </section>

        <div className="prediction-results">
          <section className={`card ${estimate ? 'price-result-card' : ''}`} aria-live="polite">
            <h2 className="card-title">Estimated listed fare</h2>
            {estimate ? (
              <>
                <p className="price-value">{pkr(estimate.predicted_fare_pkr)}</p>
                <p className="estimate-range">Estimated range {pkr(estimate.lower_pkr)} – {pkr(estimate.upper_pkr)}</p>
              </>
            ) : (
              <p className="page-subtitle">Estimate a fare to view the model result and range.</p>
            )}
          </section>
          <section className="card data-notice">
            <Info size={20} aria-hidden="true" />
            <div>
              <h2 className="card-title">Data limits</h2>
              <p>
                {history && `The data covers ${history.scrape_days} scrape dates with uneven coverage. `}
                Lead-time patterns also reflect departure and scrape dates. The model estimates listed fares.
                Demand, sales, seats remaining, and stops are unknown.
              </p>
            </div>
          </section>
          {error && <p className="card airlinify-error" role="alert">{error}</p>}
        </div>
      </div>

      <FareHistory history={history} error={historyError} />

      <section className="card airlinify-section" id="simulation">
        <h2 className="card-title">Simulated price recommendation</h2>
        <p className="page-subtitle">Adjust the assumptions to compare simulated revenue at different fares.</p>
        <fieldset className="simulation-fields" disabled={Boolean(pending)}>
          {sliders.map(({ field, label, min, max, step }) => (
            <label className="form-group" key={field}>
              <span className="form-label">
                {label} <span className="setting-value" aria-hidden="true">{assumptions[field]}</span>
              </span>
              <input
                type="range" min={min} max={max} step={step} value={assumptions[field]}
                onChange={event => {
                  const value = Number(event.target.value);
                  setAssumptions(previous => ({ ...previous, [field]: value }));
                  setRecommendation(null);
                }}
              />
            </label>
          ))}
        </fieldset>
        <div className="simulation-actions">
          <button className="btn btn-primary" type="button" disabled={!estimate || Boolean(pending)} onClick={simulatePrice}>
            {pending === 'simulation' ? 'Simulating…' : 'Run simulation'}
            <ArrowRight size={16} aria-hidden="true" />
          </button>
        </div>
        {recommendation?.simulated && (
          <div aria-live="polite">
            <dl className="simulation-results">
              <div><dt>Recommended price</dt><dd>{pkr(recommendation.recommended_price_pkr)}</dd></div>
              <div><dt>Simulated expected bookings</dt><dd>{decimal.format(recommendation.simulated_expected_bookings)}</dd></div>
              <div><dt>Simulated expected revenue</dt><dd>PKR {decimal.format(recommendation.simulated_expected_revenue_pkr)}</dd></div>
            </dl>
            <p className="page-subtitle">
              Simulated revenue at the model fare is PKR {decimal.format(recommendation.simulated_reference_revenue_pkr)}.
              The search covered {pkr(recommendation.min_price_pkr)} to {pkr(recommendation.max_price_pkr)}.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
