import { useCallback, useEffect, useState } from 'react';
import {
  checkHealth,
  createBooking,
  createLoad,
  createTrip,
  fetchLoadMatches,
  fetchLoads,
  fetchTrips,
  updateBookingStatus,
} from './api';
import CorridorDashboard from './components/CorridorDashboard';
import DriverView from './components/DriverView';
import FarmerView from './components/FarmerView';
import SmsVoiceDrawer from './components/SmsVoiceDrawer';
import { translate } from './i18n';

const BOOKINGS_STORAGE_KEY = 'rural_freight_bookings_v1';
const LANG_STORAGE_KEY = 'rural_freight_lang_v1';
const CACHED_DATA_KEY = 'rural_freight_cached_data_v1';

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

  const [activeTab, setActiveTab] = useState('farmer');
  const [smsDrawerOpen, setSmsDrawerOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState('checking');
  const [globalError, setGlobalError] = useState('');

  const [trips, setTrips] = useState(() => loadStoredJson(CACHED_DATA_KEY, { trips: [] }).trips || []);
  const [loads, setLoads] = useState(() => loadStoredJson(CACHED_DATA_KEY, { loads: [] }).loads || []);
  const [bookings, setBookings] = useState(() => {
    const parsed = loadStoredJson(BOOKINGS_STORAGE_KEY, []);
    return Array.isArray(parsed) ? parsed : [];
  });

  const [selectedLoadId, setSelectedLoadId] = useState(null);
  const [matchesData, setMatchesData] = useState(null);
  const [loadingMatches, setLoadingMatches] = useState(false);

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

  const refreshData = useCallback(async () => {
    try {
      const [health, tripsRes, loadsRes] = await Promise.all([
        checkHealth(),
        fetchTrips({ status: 'active' }),
        fetchLoads(),
      ]);
      const nextTrips = tripsRes?.trips || [];
      const nextLoads = loadsRes?.loads || [];
      setApiStatus(health?.status === 'ok' ? 'online' : 'error');
      setTrips(nextTrips);
      setLoads(nextLoads);
      setBookings((prev) => {
        const loadMap = new Map(nextLoads.map((l) => [l.id, l]));
        return prev.filter((b) => {
          const matchingLoad = loadMap.get(b.request_id);
          return matchingLoad && matchingLoad.status !== 'pending';
        });
      });
      setGlobalError('');
      try {
        localStorage.setItem(
          CACHED_DATA_KEY,
          JSON.stringify({ trips: nextTrips, loads: nextLoads })
        );
      } catch {
        // Ignore storage errors
      }
    } catch (err) {
      setApiStatus('offline');
      setGlobalError(err.message || 'Unable to reach backend API');
    }
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  const handleCreateLoad = async (payload) => {
    const created = await createLoad(payload);
    await refreshData();
    return created;
  };

  const handleFindMatches = async (loadId) => {
    setSelectedLoadId(loadId);
    setLoadingMatches(true);
    try {
      const data = await fetchLoadMatches(loadId);
      setMatchesData(data);
      return data;
    } finally {
      setLoadingMatches(false);
    }
  };

  const handleBookMatch = async ({ tripId, requestId }) => {
    const result = await createBooking({ tripId, requestId });
    setBookings((prev) => [
      result.booking,
      ...prev.filter((b) => b.id !== result.booking.id),
    ]);
    setMatchesData(null);
    setSelectedLoadId(null);
    await refreshData();
    return result;
  };

  const handlePublishTrip = async (payload) => {
    const created = await createTrip(payload);
    await refreshData();
    return created;
  };

  const handleUpdateBookingStatus = async (bookingId, { status, deliveryOtp }) => {
    const res = await updateBookingStatus(bookingId, { status, deliveryOtp });
    setBookings((prev) =>
      prev.map((b) => (b.id === bookingId ? { ...b, ...res.booking } : b))
    );
    await refreshData();
    return res;
  };

  const apiPillLabel =
    apiStatus === 'online'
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
          <div>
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
              className="btn btn-sms"
              onClick={() => setSmsDrawerOpen(true)}
            >
              {t('smsVoiceBtn')}
            </button>
            <span className={`api-pill api-${apiStatus}`}>{apiPillLabel}</span>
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
        </nav>
      </header>

      <main className="main-content">
        {apiStatus === 'offline' && (
          <div className="alert alert-warn">{t('offlineBanner')}</div>
        )}
        {globalError && apiStatus !== 'offline' && (
          <div className="alert alert-error">
            {t('backendIssue')}: {globalError}
          </div>
        )}

        {activeTab === 'farmer' && (
          <FarmerView
            lang={lang}
            loads={loads}
            bookings={bookings}
            selectedLoadId={selectedLoadId}
            matchesData={matchesData}
            loadingMatches={loadingMatches}
            onCreateLoad={handleCreateLoad}
            onFindMatches={handleFindMatches}
            onBookMatch={handleBookMatch}
          />
        )}

        {activeTab === 'driver' && (
          <DriverView
            lang={lang}
            trips={trips}
            loads={loads}
            bookings={bookings}
            onPublishTrip={handlePublishTrip}
            onUpdateBookingStatus={handleUpdateBookingStatus}
          />
        )}

        {activeTab === 'dashboard' && (
          <CorridorDashboard lang={lang} trips={trips} loads={loads} />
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
    </div>
  );
}
