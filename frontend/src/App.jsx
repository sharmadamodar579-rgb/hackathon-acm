import { useCallback, useEffect, useState } from 'react';
import {
  cancelBooking,
  checkHealth,
  createBooking,
  createLoad,
  createTrip,
  fetchBookings,
  fetchLoadMatches,
  fetchLoads,
  fetchMetrics,
  fetchTrips,
  rateBooking,
  submitDriverKyc,
  updateBookingStatus,
} from './api';
import AuthBar from './components/AuthBar';
import CorridorDashboard from './components/CorridorDashboard';
import DriverView from './components/DriverView';
import FarmerView from './components/FarmerView';
import MetricsView from './components/MetricsView';
import SmsVoiceDrawer from './components/SmsVoiceDrawer';
import { CORRIDOR_STOPS, CUSTOMER_PRESETS } from './corridorPresets';
import { translate } from './i18n';

const BOOKINGS_STORAGE_KEY = 'rural_freight_bookings_v1';
const LANG_STORAGE_KEY = 'rural_freight_lang_v1';
const CACHED_DATA_KEY = 'rural_freight_cached_data_v1';
const AUTH_STORAGE_KEY = 'rural_freight_auth_v1';

function loadStoredJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export default function App() {
  const [lang, setLang] = useState(() => {
    try {
      const saved = localStorage.getItem(LANG_STORAGE_KEY);
      return saved === 'hi' ? 'hi' : 'en';
    } catch {
      return 'en';
    }
  });
  const t = (key, vars) => translate(lang, key, vars);

  const [authState, setAuthState] = useState(() =>
    loadStoredJson(AUTH_STORAGE_KEY, { user: null, vehicles: [] })
  );
  const authUser = authState?.user || null;
  const authVehicles = authState?.vehicles || [];

  const [activeTab, setActiveTab] = useState('farmer');
  const [smsDrawerOpen, setSmsDrawerOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState('checking');
  const [initialLoading, setInitialLoading] = useState(true);
  const [wakingUp, setWakingUp] = useState(false);
  const [demoLoading, setDemoLoading] = useState(false);
  const [globalError, setGlobalError] = useState('');
  const [toasts, setToasts] = useState([]);

  const [trips, setTrips] = useState(
    () => loadStoredJson(CACHED_DATA_KEY, { trips: [] }).trips || []
  );
  const [loads, setLoads] = useState(
    () => loadStoredJson(CACHED_DATA_KEY, { loads: [] }).loads || []
  );
  const [bookings, setBookings] = useState(() => {
    const parsed = loadStoredJson(BOOKINGS_STORAGE_KEY, []);
    return Array.isArray(parsed) ? parsed : [];
  });
  const [metrics, setMetrics] = useState(
    () => loadStoredJson(CACHED_DATA_KEY, { metrics: null }).metrics || null
  );

  const [selectedLoadId, setSelectedLoadId] = useState(null);
  const [matchesData, setMatchesData] = useState(null);
  const [loadingMatches, setLoadingMatches] = useState(false);
  const [cancelSuggestions, setCancelSuggestions] = useState([]);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const addToast = useCallback(
    (type, text) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, type, text }]);
      setTimeout(() => {
        dismissToast(id);
      }, 5000);
    },
    [dismissToast]
  );

  useEffect(() => {
    try {
      localStorage.setItem(LANG_STORAGE_KEY, lang);
    } catch {
      // Ignore storage errors
    }
  }, [lang]);

  useEffect(() => {
    try {
      localStorage.setItem(BOOKINGS_STORAGE_KEY, JSON.stringify(bookings));
    } catch {
      // Ignore storage errors
    }
  }, [bookings]);

  useEffect(() => {
    try {
      localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(authState));
    } catch {
      // Ignore storage errors
    }
  }, [authState]);

  const refreshData = useCallback(async () => {
    const wakeTimer = setTimeout(() => {
      setWakingUp(true);
    }, 2500);

    try {
      const [health, tripsRes, loadsRes, bookingsRes, metricsRes] =
        await Promise.all([
          checkHealth(),
          fetchTrips({ status: 'active' }),
          fetchLoads(),
          fetchBookings(),
          fetchMetrics(),
        ]);
      const nextTrips = tripsRes?.trips || [];
      const nextLoads = loadsRes?.loads || [];
      const nextBookings = bookingsRes?.bookings || [];
      setApiStatus(health?.status === 'ok' ? 'online' : 'error');
      setTrips(nextTrips);
      setLoads(nextLoads);
      setBookings(nextBookings);
      setMetrics(metricsRes || null);
      setGlobalError('');
      try {
        localStorage.setItem(
          CACHED_DATA_KEY,
          JSON.stringify({
            trips: nextTrips,
            loads: nextLoads,
            metrics: metricsRes || null,
          })
        );
      } catch {
        // Ignore storage errors
      }
    } catch (err) {
      setApiStatus('offline');
      const msg = err.message || 'Unable to reach backend API';
      setGlobalError(msg);
      addToast('error', msg);
    } finally {
      clearTimeout(wakeTimer);
      setWakingUp(false);
      setInitialLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  const handleAuthSuccess = (user, vehicles) => {
    setAuthState({ user, vehicles: vehicles || [] });
    setActiveTab(user?.role === 'driver' ? 'driver' : 'farmer');
    addToast('success', t('loggedInAs', { name: user.name, role: user.role }));
  };

  const handleLogout = () => {
    setAuthState({ user: null, vehicles: [] });
  };

  const handleSubmitKyc = async (driverId, { licenceNumber, vehicleRcNumber }) => {
    try {
      const res = await submitDriverKyc(driverId, {
        licenceNumber,
        vehicleRcNumber,
      });
      if (authUser && authUser.id === driverId) {
        setAuthState((prev) => ({ ...prev, user: res.user }));
      }
      await refreshData();
      if (selectedLoadId != null) {
        const updatedMatches = await fetchLoadMatches(selectedLoadId);
        setMatchesData(updatedMatches);
      }
      addToast('success', t('kycSuccessMsg'));
      return res;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handleCreateLoad = async (payload) => {
    try {
      const created = await createLoad(payload);
      await refreshData();
      return created;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handleFindMatches = async (loadId) => {
    setSelectedLoadId(loadId);
    setLoadingMatches(true);
    try {
      const data = await fetchLoadMatches(loadId);
      setMatchesData(data);
      return data;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    } finally {
      setLoadingMatches(false);
    }
  };

  const handleBookMatch = async ({ tripId, requestId }) => {
    try {
      const result = await createBooking({ tripId, requestId });
      setMatchesData(null);
      setSelectedLoadId(null);
      setCancelSuggestions([]);
      await refreshData();
      addToast(
        'success',
        t('bookedMsg', {
          bookingId: result.booking.id,
          otp: result.booking.delivery_otp,
          weight: result.trip_remaining.free_weight_kg,
          volume: result.trip_remaining.free_volume_m3,
        })
      );
      return result;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handlePublishTrip = async (payload) => {
    try {
      const created = await createTrip(payload);
      await refreshData();
      addToast(
        'success',
        t('tripPublishedMsg', {
          id: created.id,
          origin: created.origin_name,
          dest: created.dest_name,
        })
      );
      return created;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handleUpdateBookingStatus = async (bookingId, { status, deliveryOtp }) => {
    try {
      const res = await updateBookingStatus(bookingId, { status, deliveryOtp });
      await refreshData();
      return res;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handleCancelBooking = async (bookingId) => {
    try {
      const res = await cancelBooking(bookingId);
      setCancelSuggestions(res.suggested_loads || []);
      await refreshData();
      addToast(
        'info',
        t('cancelledMsg', {
          id: bookingId,
          tripId: res.trip_remaining.trip_id,
          weight: res.trip_remaining.free_weight_kg,
          volume: res.trip_remaining.free_volume_m3,
        })
      );
      return res;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handleRateBooking = async (bookingId, { score, comment, raterId }) => {
    try {
      const res = await rateBooking(bookingId, { score, comment, raterId });
      await refreshData();
      if (selectedLoadId != null) {
        const updatedMatches = await fetchLoadMatches(selectedLoadId);
        setMatchesData(updatedMatches);
      }
      addToast(
        'success',
        t('ratingSavedMsg', { avg: res.driver_rating.average_score })
      );
      return res;
    } catch (err) {
      addToast('error', err.message);
      throw err;
    }
  };

  const handleLoadDemoScenario = async () => {
    setActiveTab('farmer');
    setDemoLoading(true);
    try {
      const sehore = CORRIDOR_STOPS.find((s) => s.key === 'sehore');
      const indore = CORRIDOR_STOPS.find((s) => s.key === 'indore');
      const customerId =
        authUser && authUser.role !== 'driver'
          ? authUser.id
          : CUSTOMER_PRESETS[0].id;
      const deadlineIso = new Date(Date.now() + 24 * 3600 * 1000).toISOString();

      const created = await createLoad({
        customer_id: customerId,
        pickup_name: sehore.name,
        pickup_lat: sehore.lat,
        pickup_lng: sehore.lng,
        drop_name: indore.name,
        drop_lat: indore.lat,
        drop_lng: indore.lng,
        goods_type: 'vegetables',
        weight_kg: 180,
        volume_m3: 1.1,
        deadline: deadlineIso,
      });
      await refreshData();
      await handleFindMatches(created.id);
      addToast('success', t('demoLoadedToast'));
    } catch (err) {
      addToast('error', err.message || 'Could not load demo scenario');
    } finally {
      setDemoLoading(false);
    }
  };

  const apiPillLabel = wakingUp
    ? t('apiWaking')
    : apiStatus === 'online'
      ? t('apiOnline')
      : apiStatus === 'checking'
        ? t('apiChecking')
        : apiStatus === 'offline'
          ? t('apiOffline')
          : t('apiError');

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="header-inner">
          <div className="brand-block">
            <p className="brand-eyebrow">{t('brandEyebrow')}</p>
            <h1>{t('appTitle')}</h1>
          </div>
          <div className="header-actions">
            <div className="lang-toggle" role="group" aria-label="Language toggle">
              <button
                type="button"
                className={`lang-btn ${lang === 'en' ? 'lang-active' : ''}`}
                onClick={() => setLang('en')}
              >
                EN
              </button>
              <button
                type="button"
                className={`lang-btn ${lang === 'hi' ? 'lang-active' : ''}`}
                onClick={() => setLang('hi')}
              >
                हिं
              </button>
            </div>
            <button
              type="button"
              className="btn btn-demo"
              disabled={demoLoading}
              onClick={handleLoadDemoScenario}
            >
              {demoLoading ? t('loadingDemoBtn') : t('loadDemoBtn')}
            </button>
            <button
              type="button"
              className="btn btn-sms"
              onClick={() => setSmsDrawerOpen(true)}
            >
              {t('smsVoiceBtn')}
            </button>
            <span className={`api-pill api-${wakingUp ? 'checking' : apiStatus}`}>
              {apiPillLabel}
            </span>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={refreshData}
            >
              {t('sync')}
            </button>
          </div>
        </div>

        <nav className="tab-bar" aria-label="Primary Views">
          <button
            type="button"
            className={`tab-btn ${activeTab === 'farmer' ? 'tab-active' : ''}`}
            onClick={() => setActiveTab('farmer')}
          >
            {t('tabFarmer')}
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'driver' ? 'tab-active' : ''}`}
            onClick={() => setActiveTab('driver')}
          >
            {t('tabDriver')}
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'dashboard' ? 'tab-active' : ''}`}
            onClick={() => setActiveTab('dashboard')}
          >
            {t('tabDashboard')}
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === 'metrics' ? 'tab-active' : ''}`}
            onClick={() => setActiveTab('metrics')}
          >
            {t('tabMetrics')}
          </button>
        </nav>
      </header>

      <main className="main-content">
        <AuthBar
          lang={lang}
          authUser={authUser}
          onAuthSuccess={handleAuthSuccess}
          onLogout={handleLogout}
        />

        {wakingUp && (
          <div className="alert alert-warn" role="status">
            {t('wakingBackendBanner')}
          </div>
        )}
        {!wakingUp && apiStatus === 'offline' && (
          <div className="alert alert-warn">{t('offlineBanner')}</div>
        )}
        {globalError && apiStatus !== 'offline' && !wakingUp && (
          <div className="alert alert-error">
            {t('backendIssue')}: {globalError}
          </div>
        )}

        {activeTab === 'farmer' && (
          <FarmerView
            lang={lang}
            authUser={authUser}
            initialLoading={initialLoading}
            loads={loads}
            bookings={bookings}
            selectedLoadId={selectedLoadId}
            matchesData={matchesData}
            loadingMatches={loadingMatches}
            cancelSuggestions={cancelSuggestions}
            onCreateLoad={handleCreateLoad}
            onFindMatches={handleFindMatches}
            onBookMatch={handleBookMatch}
            onCancelBooking={handleCancelBooking}
            onRateBooking={handleRateBooking}
          />
        )}

        {activeTab === 'driver' && (
          <DriverView
            lang={lang}
            authUser={authUser}
            authVehicles={authVehicles}
            initialLoading={initialLoading}
            trips={trips}
            loads={loads}
            bookings={bookings}
            cancelSuggestions={cancelSuggestions}
            onPublishTrip={handlePublishTrip}
            onUpdateBookingStatus={handleUpdateBookingStatus}
            onCancelBooking={handleCancelBooking}
            onBookSuggested={handleBookMatch}
            onSubmitKyc={handleSubmitKyc}
          />
        )}

        {activeTab === 'dashboard' && (
          <CorridorDashboard
            lang={lang}
            initialLoading={initialLoading}
            trips={trips}
            loads={loads}
          />
        )}

        {activeTab === 'metrics' && (
          <MetricsView
            lang={lang}
            initialLoading={initialLoading}
            metrics={metrics}
            onRefresh={refreshData}
          />
        )}
      </main>

      <SmsVoiceDrawer
        isOpen={smsDrawerOpen}
        lang={lang}
        onClose={() => setSmsDrawerOpen(false)}
        onCreateLoad={handleCreateLoad}
        onFindMatches={handleFindMatches}
        onBookMatch={handleBookMatch}
      />

      {toasts.length > 0 && (
        <div className="toast-stack" aria-live="polite">
          {toasts.map((toast) => (
            <div key={toast.id} className={`toast toast-${toast.type}`}>
              <span className="toast-text">{toast.text}</span>
              <button
                type="button"
                className="toast-close"
                aria-label="Dismiss notification"
                onClick={() => dismissToast(toast.id)}
              >
                &times;
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
