import { useEffect, useState } from 'react';
import {
  CORRIDOR_STOPS,
  CUSTOMER_PRESETS,
  GOODS_TYPES,
  defaultDateTimeLocal,
  formatMetric,
  formatShortDateTime,
} from '../corridorPresets';
import { translate } from '../i18n';

const DRAFT_LOAD_KEY = 'rural_freight_draft_load_v1';

function getInitialLoadDraft() {
  const defaults = {
    customerId: CUSTOMER_PRESETS[0].id,
    pickupKey: 'sehore',
    dropKey: 'indore',
    goodsType: 'vegetables',
    weightKg: '180',
    volumeM3: '1.1',
    deadline: defaultDateTimeLocal(24),
  };
  try {
    const raw = localStorage.getItem(DRAFT_LOAD_KEY);
    if (!raw) return defaults;
    return { ...defaults, ...JSON.parse(raw) };
  } catch {
    return defaults;
  }
}

export default function FarmerView({
  lang,
  loads,
  bookings,
  selectedLoadId,
  matchesData,
  loadingMatches,
  onCreateLoad,
  onFindMatches,
  onBookMatch,
}) {
  const t = (key, vars) => translate(lang, key, vars);
  const [draft, setDraft] = useState(getInitialLoadDraft);

  const [submitting, setSubmitting] = useState(false);
  const [bookingTripId, setBookingTripId] = useState(null);
  const [feedback, setFeedback] = useState(null);

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_LOAD_KEY, JSON.stringify(draft));
    } catch {
      // Ignore storage errors
    }
  }, [draft]);

  const updateDraft = (field, value) => {
    setDraft((prev) => ({ ...prev, [field]: value }));
  };

  const resetDraft = () => {
    const fresh = {
      customerId: CUSTOMER_PRESETS[0].id,
      pickupKey: 'sehore',
      dropKey: 'indore',
      goodsType: 'vegetables',
      weightKg: '180',
      volumeM3: '1.1',
      deadline: defaultDateTimeLocal(24),
    };
    setDraft(fresh);
    try {
      localStorage.removeItem(DRAFT_LOAD_KEY);
    } catch {
      // Ignore storage errors
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setFeedback(null);

    const pickup = CORRIDOR_STOPS.find((s) => s.key === draft.pickupKey);
    const drop = CORRIDOR_STOPS.find((s) => s.key === draft.dropKey);
    if (!pickup || !drop) return;
    if (pickup.key === drop.key) {
      setFeedback({ type: 'error', text: t('sameStopsError') });
      return;
    }

    setSubmitting(true);
    try {
      const created = await onCreateLoad({
        customer_id: Number(draft.customerId),
        pickup_name: pickup.name,
        pickup_lat: pickup.lat,
        pickup_lng: pickup.lng,
        drop_name: drop.name,
        drop_lat: drop.lat,
        drop_lng: drop.lng,
        goods_type: draft.goodsType,
        weight_kg: Number(draft.weightKg),
        volume_m3: Number(draft.volumeM3),
        deadline: new Date(draft.deadline).toISOString(),
      });
      setFeedback({
        type: 'success',
        text: t('loadPostedMsg', {
          id: created.id,
          pickup: created.pickup_name,
          drop: created.drop_name,
        }),
      });
      await onFindMatches(created.id);
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  const handleBook = async (tripId, requestId) => {
    setFeedback(null);
    setBookingTripId(tripId);
    try {
      const res = await onBookMatch({ tripId, requestId });
      setFeedback({
        type: 'success',
        text: t('bookedMsg', {
          bookingId: res.booking.id,
          otp: res.booking.delivery_otp,
          weight: formatMetric(res.trip_remaining.free_weight_kg),
          volume: formatMetric(res.trip_remaining.free_volume_m3),
        }),
      });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setBookingTripId(null);
    }
  };

  const matches = matchesData?.matches || [];

  return (
    <div className="view-stack">
      <section className="card">
        <div className="section-head">
          <h2>{t('postFreightLoad')}</h2>
          <div className="draft-actions">
            <span className="hint">{t('draftSaved')}</span>
            <button
              type="button"
              className="btn-link"
              onClick={resetDraft}
            >
              {t('resetDraft')}
            </button>
          </div>
        </div>

        <form className="form-grid" onSubmit={handleSubmit}>
          <label className="field field-full">
            <span>{t('customerLabel')}</span>
            <select
              value={draft.customerId}
              onChange={(e) => updateDraft('customerId', Number(e.target.value))}
            >
              {CUSTOMER_PRESETS.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('pickupHub')}</span>
            <select
              value={draft.pickupKey}
              onChange={(e) => updateDraft('pickupKey', e.target.value)}
            >
              {CORRIDOR_STOPS.map((stop) => (
                <option key={stop.key} value={stop.key}>
                  {stop.name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('dropHub')}</span>
            <select
              value={draft.dropKey}
              onChange={(e) => updateDraft('dropKey', e.target.value)}
            >
              {CORRIDOR_STOPS.map((stop) => (
                <option key={stop.key} value={stop.key}>
                  {stop.name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('goodsType')}</span>
            <select
              value={draft.goodsType}
              onChange={(e) => updateDraft('goodsType', e.target.value)}
            >
              {GOODS_TYPES.map((g) => (
                <option key={g.value} value={g.value}>
                  {t(`goods_${g.value}`)}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('deliveryDeadline')}</span>
            <input
              type="datetime-local"
              value={draft.deadline}
              onChange={(e) => updateDraft('deadline', e.target.value)}
              required
            />
          </label>

          <label className="field">
            <span>{t('weightKg')}</span>
            <input
              type="number"
              min="1"
              step="1"
              value={draft.weightKg}
              onChange={(e) => updateDraft('weightKg', e.target.value)}
              required
            />
          </label>

          <label className="field">
            <span>{t('volumeM3')}</span>
            <input
              type="number"
              min="0.1"
              step="0.1"
              value={draft.volumeM3}
              onChange={(e) => updateDraft('volumeM3', e.target.value)}
              required
            />
          </label>

          <div className="field-full">
            <button
              type="submit"
              className="btn btn-primary btn-block"
              disabled={submitting}
            >
              {submitting ? t('postingLoad') : t('postAndFindMatches')}
            </button>
          </div>
        </form>

        {feedback && (
          <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>
        )}
      </section>

      {selectedLoadId != null && (
        <section className="card">
          <div className="section-head">
            <h2>{t('rankedMatchesTitle', { id: selectedLoadId })}</h2>
            {loadingMatches && (
              <span className="hint">{t('matchingInProgress')}</span>
            )}
          </div>

          {!loadingMatches && matches.length === 0 && (
            <p className="empty-state">
              {t('noMatchesFound', { id: selectedLoadId })}
            </p>
          )}

          <div className="item-list">
            {matches.map((match) => {
              const { trip, pricing_breakdown: price } = match;
              const detourPct = (match.detour_ratio * 100).toFixed(1);
              return (
                <article key={trip.id} className="item-card">
                  <div className="item-top">
                    <div>
                      <strong>{trip.vehicle_type || `Trip #${trip.id}`}</strong>
                      <div className="muted">
                        {t('driverLabel')}: {trip.driver_name || `#${trip.driver_id}`} ·{' '}
                        {t('ratingLabel')} {match.driver_rating}/5
                      </div>
                    </div>
                    <span className="badge badge-green">
                      {t('matchPct', { pct: (match.score * 100).toFixed(0) })}
                    </span>
                  </div>

                  <div className="route-line">
                    {trip.origin_name} &rarr; {trip.dest_name}
                    {trip.is_return_trip && (
                      <span className="badge badge-teal">{t('returnTripBadge')}</span>
                    )}
                  </div>

                  <div className="meta-grid">
                    <span>
                      {t('detourLabel')}: +{match.detour_km} km ({detourPct}%)
                    </span>
                    <span>
                      {t('etaLabel')}: {formatShortDateTime(match.estimated_arrival)}
                    </span>
                    <span>
                      {t('freeCapLabel')}: {formatMetric(trip.free_weight_kg)} kg /{' '}
                      {formatMetric(trip.free_volume_m3)} m³
                    </span>
                    <span>
                      {t('sourceLabel')}: {match.distance_source.toUpperCase()}
                    </span>
                  </div>

                  <div className="price-box">
                    <div>
                      <span className="muted">
                        {t('shareLabel', {
                          dim: price.binding_dimension,
                          base: price.base_share,
                          detour: price.detour_share,
                        })}
                      </span>
                      <div className="price-total">
                        {t('estCostLabel', { cost: match.estimated_cost_share })}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={bookingTripId === trip.id}
                      onClick={() => handleBook(trip.id, selectedLoadId)}
                    >
                      {bookingTripId === trip.id ? t('bookingProgress') : t('bookNow')}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {bookings.length > 0 && (
        <section className="card">
          <div className="section-head">
            <h2>{t('myBookingsTitle')}</h2>
            <span className="hint">{t('bookedCount', { count: bookings.length })}</span>
          </div>
          <div className="item-list">
            {bookings.map((b) => (
              <div key={b.id} className="item-card compact">
                <div className="item-top">
                  <strong>
                    #{b.id} · {t('loadLabel')} #{b.request_id} &rarr; Trip #{b.trip_id}
                  </strong>
                  <span className={`badge badge-status-${b.status}`}>
                    {t(`status_${b.status}`)}
                  </span>
                </div>
                <div className="meta-grid">
                  <span>
                    {t('allocatedLabel')}: {b.allocated_weight_kg} kg /{' '}
                    {b.allocated_volume_m3} m³
                  </span>
                  <span>
                    {t('costShareLabel')}: ₹{b.cost_share}
                  </span>
                  {b.delivery_otp && (
                    <span>
                      {t('deliveryOtpLabel')}:{' '}
                      <code className="otp-code">{b.delivery_otp}</code>
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="card">
        <div className="section-head">
          <h2>{t('freightRequestsTitle', { count: loads.length })}</h2>
          <span className="hint">{t('tapFindMatchesHint')}</span>
        </div>

        {loads.length === 0 ? (
          <p className="empty-state">{t('noLoadsYet')}</p>
        ) : (
          <div className="item-list">
            {loads.map((load) => (
              <div key={load.id} className="item-card compact">
                <div className="item-top">
                  <div>
                    <strong>
                      #{load.id} · {load.pickup_name} &rarr; {load.drop_name}
                    </strong>
                    <div className="muted">
                      {t(`goods_${load.goods_type}`)} · {load.weight_kg} kg /{' '}
                      {load.volume_m3} m³ · {t('dueLabel')}{' '}
                      {formatShortDateTime(load.deadline)}
                    </div>
                  </div>
                  <span className={`badge badge-status-${load.status}`}>
                    {t(`status_${load.status}`)}
                  </span>
                </div>
                {load.status === 'pending' && (
                  <div className="card-actions">
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => onFindMatches(load.id)}
                    >
                      {t('findMatches')}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
