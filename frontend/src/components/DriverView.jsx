import { useEffect, useMemo, useState } from 'react';
import {
  CORRIDOR_STOPS,
  VEHICLE_PRESETS,
  defaultDateTimeLocal,
  formatMetric,
  formatShortDateTime,
} from '../corridorPresets';
import { translate } from '../i18n';

const DRAFT_TRIP_KEY = 'rural_freight_draft_trip_v1';

function getInitialTripDraft() {
  const defaults = {
    vehicleId: VEHICLE_PRESETS[0].id,
    originKey: 'bhopal',
    destKey: 'indore',
    departureTime: defaultDateTimeLocal(6),
    freeWeightKg: String(VEHICLE_PRESETS[0].maxWeightKg),
    freeVolumeM3: String(VEHICLE_PRESETS[0].maxVolumeM3),
    baseTripCost: '3200',
    isReturnTrip: false,
  };
  try {
    const raw = localStorage.getItem(DRAFT_TRIP_KEY);
    if (!raw) return defaults;
    return { ...defaults, ...JSON.parse(raw) };
  } catch {
    return defaults;
  }
}

export default function DriverView({
  lang,
  authUser,
  authVehicles,
  initialLoading,
  trips,
  loads,
  bookings,
  cancelSuggestions,
  onPublishTrip,
  onUpdateBookingStatus,
  onCancelBooking,
  onBookSuggested,
  onSubmitKyc,
}) {
  const t = (key, vars) => translate(lang, key, vars);
  const [draft, setDraft] = useState(getInitialTripDraft);
  const [returnOnlyFilter, setReturnOnlyFilter] = useState(false);

  const [publishing, setPublishing] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [otpInputs, setOtpInputs] = useState({});
  const [bookingErrors, setBookingErrors] = useState({});
  const [updatingBookingId, setUpdatingBookingId] = useState(null);

  const [licenceNumber, setLicenceNumber] = useState('MP04-2021-009911');
  const [vehicleRcNumber, setVehicleRcNumber] = useState('MP04-LA-4455');
  const [kycBusy, setKycBusy] = useState(false);
  const [kycFeedback, setKycFeedback] = useState(null);

  const vehicleOptions = useMemo(() => {
    const combined = [...VEHICLE_PRESETS];
    (authVehicles || []).forEach((v) => {
      if (!combined.some((item) => item.id === v.id)) {
        combined.unshift({
          id: v.id,
          label: `${v.vehicle_type} (${v.max_weight_kg} kg / ${v.max_volume_m3} m³)`,
          maxWeightKg: v.max_weight_kg,
          maxVolumeM3: v.max_volume_m3,
        });
      }
    });
    return combined;
  }, [authVehicles]);

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_TRIP_KEY, JSON.stringify(draft));
    } catch {
      // Ignore storage errors
    }
  }, [draft]);

  const updateDraft = (field, value) => {
    setDraft((prev) => ({ ...prev, [field]: value }));
  };

  const resetDraft = () => {
    const fresh = {
      vehicleId: vehicleOptions[0]?.id || VEHICLE_PRESETS[0].id,
      originKey: 'bhopal',
      destKey: 'indore',
      departureTime: defaultDateTimeLocal(6),
      freeWeightKg: String(vehicleOptions[0]?.maxWeightKg || VEHICLE_PRESETS[0].maxWeightKg),
      freeVolumeM3: String(vehicleOptions[0]?.maxVolumeM3 || VEHICLE_PRESETS[0].maxVolumeM3),
      baseTripCost: '3200',
      isReturnTrip: false,
    };
    setDraft(fresh);
    try {
      localStorage.removeItem(DRAFT_TRIP_KEY);
    } catch {
      // Ignore storage errors
    }
  };

  const handleVehicleChange = (newId) => {
    const id = Number(newId);
    const preset = vehicleOptions.find((v) => v.id === id);
    setDraft((prev) => ({
      ...prev,
      vehicleId: id,
      freeWeightKg: preset ? String(preset.maxWeightKg) : prev.freeWeightKg,
      freeVolumeM3: preset ? String(preset.maxVolumeM3) : prev.freeVolumeM3,
    }));
  };

  const handleReturnToggle = (checked) => {
    setDraft((prev) => {
      let nextOrigin = prev.originKey;
      let nextDest = prev.destKey;
      if (checked && prev.originKey === 'bhopal' && prev.destKey === 'indore') {
        nextOrigin = 'indore';
        nextDest = 'bhopal';
      } else if (!checked && prev.originKey === 'indore' && prev.destKey === 'bhopal') {
        nextOrigin = 'bhopal';
        nextDest = 'indore';
      }
      return {
        ...prev,
        isReturnTrip: checked,
        originKey: nextOrigin,
        destKey: nextDest,
      };
    });
  };

  const handlePublish = async (event) => {
    event.preventDefault();
    setFeedback(null);

    const origin = CORRIDOR_STOPS.find((s) => s.key === draft.originKey);
    const dest = CORRIDOR_STOPS.find((s) => s.key === draft.destKey);
    if (!origin || !dest) return;
    if (origin.key === dest.key) {
      setFeedback({ type: 'error', text: t('originDestError') });
      return;
    }

    setPublishing(true);
    try {
      const created = await onPublishTrip({
        vehicle_id: Number(draft.vehicleId),
        origin_name: origin.name,
        origin_lat: origin.lat,
        origin_lng: origin.lng,
        dest_name: dest.name,
        dest_lat: dest.lat,
        dest_lng: dest.lng,
        departure_time: new Date(draft.departureTime).toISOString(),
        free_weight_kg: Number(draft.freeWeightKg),
        free_volume_m3: Number(draft.freeVolumeM3),
        base_trip_cost: Number(draft.baseTripCost),
        is_return_trip: draft.isReturnTrip,
      });
      setFeedback({
        type: 'success',
        text: t('tripPublishedMsg', {
          id: created.id,
          origin: created.origin_name,
          dest: created.dest_name,
        }),
      });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message });
    } finally {
      setPublishing(false);
    }
  };

  const activeDriverId =
    authUser && authUser.role === 'driver' ? authUser.id : 4;

  const handleKycSubmit = async (e) => {
    e.preventDefault();
    setKycFeedback(null);
    setKycBusy(true);
    try {
      await onSubmitKyc(activeDriverId, { licenceNumber, vehicleRcNumber });
      setKycFeedback({ type: 'success', text: t('kycSuccessMsg') });
    } catch (err) {
      setKycFeedback({ type: 'error', text: err.message });
    } finally {
      setKycBusy(false);
    }
  };

  const handleStatusStep = async (bookingId, nextStatus) => {
    setBookingErrors((prev) => ({ ...prev, [bookingId]: '' }));
    setUpdatingBookingId(bookingId);
    try {
      await onUpdateBookingStatus(bookingId, {
        status: nextStatus,
        deliveryOtp: nextStatus === 'Delivered' ? otpInputs[bookingId] || '' : undefined,
      });
    } catch (err) {
      setBookingErrors((prev) => ({ ...prev, [bookingId]: err.message }));
    } finally {
      setUpdatingBookingId(null);
    }
  };

  const handleCancel = async (bookingId) => {
    setBookingErrors((prev) => ({ ...prev, [bookingId]: '' }));
    setUpdatingBookingId(bookingId);
    try {
      await onCancelBooking(bookingId);
    } catch (err) {
      setBookingErrors((prev) => ({ ...prev, [bookingId]: err.message }));
    } finally {
      setUpdatingBookingId(null);
    }
  };

  const visibleTrips = returnOnlyFilter
    ? trips.filter((tItem) => tItem.is_return_trip)
    : trips;

  const findTrip = (tripId) => trips.find((tItem) => tItem.id === tripId);
  const findLoad = (requestId) => loads.find((l) => l.id === requestId);

  return (
    <div className="view-stack">
      <section className="card">
        <div className="section-head">
          <h2>{t('kycTitle')}</h2>
          {authUser?.role === 'driver' && (
            <span
              className={`badge ${
                authUser.is_verified ? 'badge-green' : 'badge-status-pending'
              }`}
            >
              {authUser.is_verified
                ? t('verifiedDriverBadge')
                : t('unverifiedDriverBadge')}
            </span>
          )}
        </div>

        <form className="form-grid" onSubmit={handleKycSubmit}>
          <label className="field">
            <span>{t('kycLicenceLabel')}</span>
            <input
              type="text"
              value={licenceNumber}
              onChange={(e) => setLicenceNumber(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>{t('kycRcLabel')}</span>
            <input
              type="text"
              value={vehicleRcNumber}
              onChange={(e) => setVehicleRcNumber(e.target.value)}
              required
            />
          </label>
          <div className="field-full">
            <button
              type="submit"
              className="btn btn-secondary btn-block"
              disabled={kycBusy}
            >
              {kycBusy ? t('kycSubmitting') : t('kycSubmitBtn')}
            </button>
          </div>
        </form>

        {kycFeedback && (
          <div className={`alert alert-${kycFeedback.type}`}>
            {kycFeedback.text}
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-head">
          <h2>{t('publishTripTitle')}</h2>
          <div className="draft-actions">
            <span className="hint">{t('draftSaved')}</span>
            <button type="button" className="btn-link" onClick={resetDraft}>
              {t('resetDraft')}
            </button>
          </div>
        </div>

        <form className="form-grid" onSubmit={handlePublish}>
          <label className="field field-full">
            <span>{t('vehicleLabel')}</span>
            <select
              value={draft.vehicleId}
              onChange={(e) => handleVehicleChange(e.target.value)}
            >
              {vehicleOptions.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.label}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('originHub')}</span>
            <select
              value={draft.originKey}
              onChange={(e) => updateDraft('originKey', e.target.value)}
            >
              {CORRIDOR_STOPS.map((stop) => (
                <option key={stop.key} value={stop.key}>
                  {stop.name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('destinationHub')}</span>
            <select
              value={draft.destKey}
              onChange={(e) => updateDraft('destKey', e.target.value)}
            >
              {CORRIDOR_STOPS.map((stop) => (
                <option key={stop.key} value={stop.key}>
                  {stop.name}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>{t('departureTime')}</span>
            <input
              type="datetime-local"
              value={draft.departureTime}
              onChange={(e) => updateDraft('departureTime', e.target.value)}
              required
            />
          </label>

          <label className="field">
            <span>{t('baseTripCost')}</span>
            <input
              type="number"
              min="100"
              step="50"
              value={draft.baseTripCost}
              onChange={(e) => updateDraft('baseTripCost', e.target.value)}
              required
            />
          </label>

          <label className="field">
            <span>{t('freeWeightKg')}</span>
            <input
              type="number"
              min="1"
              step="1"
              value={draft.freeWeightKg}
              onChange={(e) => updateDraft('freeWeightKg', e.target.value)}
              required
            />
          </label>

          <label className="field">
            <span>{t('freeVolumeM3')}</span>
            <input
              type="number"
              min="0.1"
              step="0.1"
              value={draft.freeVolumeM3}
              onChange={(e) => updateDraft('freeVolumeM3', e.target.value)}
              required
            />
          </label>

          <label className="checkbox-row field-full">
            <input
              type="checkbox"
              checked={draft.isReturnTrip}
              onChange={(e) => handleReturnToggle(e.target.checked)}
            />
            <span>{t('markReturnTrip')}</span>
          </label>

          <div className="field-full">
            <button
              type="submit"
              className="btn btn-primary btn-block"
              disabled={publishing}
            >
              {publishing ? t('publishingTrip') : t('publishTripBtn')}
            </button>
          </div>
        </form>

        {feedback && (
          <div className={`alert alert-${feedback.type}`}>{feedback.text}</div>
        )}
      </section>

      {cancelSuggestions && cancelSuggestions.length > 0 && (
        <section className="card">
          <div className="section-head">
            <h2>{t('rematchTitle')}</h2>
          </div>
          <div className="item-list">
            {cancelSuggestions.map((item) => (
              <div key={item.load.id} className="item-card compact">
                <div className="item-top">
                  <div>
                    <strong>
                      #{item.load.id} · {item.load.pickup_name} &rarr;{' '}
                      {item.load.drop_name}
                    </strong>
                    <div className="muted">
                      {t(`goods_${item.load.goods_type}`)} · {item.load.weight_kg} kg /{' '}
                      {item.load.volume_m3} m³ · Est. ₹{item.estimated_cost_share}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() =>
                      onBookSuggested({ tripId: item.trip_id, requestId: item.load.id })
                    }
                  >
                    {t('bookSuggestedBtn')}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="card">
        <div className="section-head">
          <h2>{t('pooledBookingsTitle', { count: bookings.length })}</h2>
          <span className="hint">{t('statusFlowHint')}</span>
        </div>

        {bookings.length === 0 ? (
          <p className="empty-state">{t('noBookingsHint')}</p>
        ) : (
          <div className="item-list">
            {bookings.map((b) => {
              const trip = findTrip(b.trip_id);
              const load = findLoad(b.request_id);
              const busy = updatingBookingId === b.id;
              return (
                <article key={b.id} className="item-card">
                  <div className="item-top">
                    <div>
                      <strong>
                        #{b.id} · {t('loadLabel')} #{b.request_id}
                      </strong>
                      <div className="muted">
                        {load
                          ? `${load.pickup_name} -> ${load.drop_name} (${t(`goods_${load.goods_type}`)})`
                          : `Trip #${b.trip_id}`}
                      </div>
                    </div>
                    <span className={`badge badge-status-${b.status}`}>
                      {t(`status_${b.status}`)}
                    </span>
                  </div>

                  <div className="meta-grid">
                    <span>
                      {t('loadLabel')}: {b.allocated_weight_kg} kg /{' '}
                      {b.allocated_volume_m3} m³
                    </span>
                    <span>
                      {t('fareShareLabel')}: ₹{b.cost_share}
                    </span>
                    {trip && (
                      <span>
                        {t('tripRemainingLabel', { id: trip.id })}:{' '}
                        {formatMetric(trip.free_weight_kg)} kg /{' '}
                        {formatMetric(trip.free_volume_m3)} m³
                      </span>
                    )}
                  </div>

                  <div className="status-actions">
                    {b.status === 'booked' && (
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={busy}
                        onClick={() => handleStatusStep(b.id, 'Picked up')}
                      >
                        {busy ? t('updating') : t('markPickedUp')}
                      </button>
                    )}

                    {b.status === 'picked_up' && (
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={busy}
                        onClick={() => handleStatusStep(b.id, 'In transit')}
                      >
                        {busy ? t('updating') : t('markInTransit')}
                      </button>
                    )}

                    {(b.status === 'booked' || b.status === 'picked_up') && (
                      <button
                        type="button"
                        className="btn btn-danger"
                        disabled={busy}
                        onClick={() => handleCancel(b.id)}
                      >
                        {t('cancelBookingBtn')}
                      </button>
                    )}

                    {b.status === 'in_transit' && (
                      <div className="otp-row">
                        <input
                          type="text"
                          inputMode="numeric"
                          maxLength={6}
                          placeholder={t('enterOtpPlaceholder')}
                          value={otpInputs[b.id] || ''}
                          onChange={(e) =>
                            setOtpInputs((prev) => ({
                              ...prev,
                              [b.id]: e.target.value,
                            }))
                          }
                        />
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={busy}
                          onClick={() => handleStatusStep(b.id, 'Delivered')}
                        >
                          {busy ? t('verifying') : t('verifyOtpDeliver')}
                        </button>
                      </div>
                    )}

                    {b.status === 'delivered' && (
                      <span className="delivered-note">
                        {t('deliveryVerifiedNote')}
                        {b.rating ? ` ★ ${b.rating.score}/5` : ''}
                      </span>
                    )}
                  </div>

                  {bookingErrors[b.id] && (
                    <div className="alert alert-error">{bookingErrors[b.id]}</div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-head">
          <h2>{t('activeTripsTitle', { count: visibleTrips.length })}</h2>
          <label className="checkbox-inline">
            <input
              type="checkbox"
              checked={returnOnlyFilter}
              onChange={(e) => setReturnOnlyFilter(e.target.checked)}
            />
            <span>{t('returnTripsOnly')}</span>
          </label>
        </div>

        {initialLoading && visibleTrips.length === 0 ? (
          <p className="loading-state">{t('loadingData')}</p>
        ) : visibleTrips.length === 0 ? (
          <p className="empty-state">{t('noTripsYet')}</p>
        ) : (
          <div className="item-list">
            {visibleTrips.map((trip) => (
              <div key={trip.id} className="item-card compact">
                <div className="item-top">
                  <div>
                    <strong>
                      Trip #{trip.id} · {trip.origin_name} &rarr; {trip.dest_name}
                    </strong>
                    <div className="muted driver-meta-row">
                      <span>
                        {trip.vehicle_type} · {trip.driver_name} · {t('departsLabel')}{' '}
                        {formatShortDateTime(trip.departure_time)}
                      </span>
                      {trip.driver_is_verified && (
                        <span className="badge badge-green">
                          {t('verifiedDriverBadge')}
                        </span>
                      )}
                    </div>
                  </div>
                  {trip.is_return_trip && (
                    <span className="badge badge-teal">{t('returnTripBadge')}</span>
                  )}
                </div>
                <div className="meta-grid">
                  <span>
                    {t('remainingLabel')}:{' '}
                    <strong>{formatMetric(trip.free_weight_kg)} kg</strong> /{' '}
                    <strong>{formatMetric(trip.free_volume_m3)} m³</strong>
                  </span>
                  <span>
                    {t('baseCostLabel')}: Rs. {trip.base_trip_cost}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
