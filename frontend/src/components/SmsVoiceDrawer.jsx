import { useMemo, useRef, useState } from 'react';
import { CORRIDOR_STOPS, CUSTOMER_PRESETS } from '../corridorPresets';
import { translate } from '../i18n';

const STOP_ALIASES = {
  bhopal: ['bhopal', 'भोपाल'],
  sehore: ['sehore', 'सीहोर'],
  ashta: ['ashta', 'आष्टा'],
  dewas: ['dewas', 'देवास'],
  indore: ['indore', 'इंदौर'],
};

const GOODS_ALIASES = {
  vegetables: ['vegetable', 'vegetables', 'veggies', 'sabzi', 'tomato', 'onion', 'सब्जी', 'सब्जियां', 'प्याज', 'टमाटर'],
  grain: ['grain', 'wheat', 'soybean', 'pulse', 'gehu', 'अनाज', 'गेहूं', 'सोयाबीन', 'दाल'],
  fertilizer: ['fertilizer', 'urea', 'seed', 'seeds', 'khad', 'खाद', 'बीज', 'यूरिया'],
  packaged: ['packaged', 'package', 'box', 'grocery', 'पैकेज्ड', 'सामान'],
  dairy: ['dairy', 'milk', 'दूध', 'डेयरी'],
  agri_inputs: ['agri', 'equipment', 'pump', 'कृषि'],
};

const SAMPLE_MESSAGES = [
  'BOOK SEHORE TO INDORE VEGETABLES 180KG',
  'BOOK ASHTA TO INDORE GRAIN 450KG',
  'बुकिंग सीहोर से इंदौर सब्जी 200 किलो',
];

function parseSmsOrVoice(text) {
  const normalized = (text || '').toLowerCase();

  // Find stop mentions ordered by first occurrence in text
  const foundStops = [];
  Object.entries(STOP_ALIASES).forEach(([key, aliases]) => {
    let earliestIdx = -1;
    aliases.forEach((alias) => {
      const idx = normalized.indexOf(alias);
      if (idx !== -1 && (earliestIdx === -1 || idx < earliestIdx)) {
        earliestIdx = idx;
      }
    });
    if (earliestIdx !== -1) {
      foundStops.push({ key, idx: earliestIdx });
    }
  });
  foundStops.sort((a, b) => a.idx - b.idx);

  const pickupKey = foundStops[0]?.key || 'sehore';
  let dropKey = foundStops[1]?.key || (pickupKey === 'indore' ? 'bhopal' : 'indore');
  if (dropKey === pickupKey) {
    dropKey = pickupKey === 'indore' ? 'bhopal' : 'indore';
  }

  let goodsType = 'vegetables';
  for (const [goods, aliases] of Object.entries(GOODS_ALIASES)) {
    if (aliases.some((alias) => normalized.includes(alias))) {
      goodsType = goods;
      break;
    }
  }

  const weightMatch = normalized.match(/(\d+(?:\.\d+)?)\s*(?:kg|kgs|kilo|किलो)?/i);
  const weightKg = weightMatch ? Math.max(10, Math.min(2500, Number(weightMatch[1]))) : 180;
  const volumeM3 = Number((Math.max(0.3, weightKg / 180)).toFixed(1));

  return { pickupKey, dropKey, goodsType, weightKg, volumeM3 };
}

export default function SmsVoiceDrawer({
  isOpen,
  lang,
  onClose,
  onCreateLoad,
  onFindMatches,
  onBookMatch,
}) {
  const t = (key, vars) => translate(lang, key, vars);
  const [mode, setMode] = useState('sms');
  const [messageText, setMessageText] = useState(SAMPLE_MESSAGES[0]);
  const [listening, setListening] = useState(false);
  const [voiceWarning, setVoiceWarning] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [smsConfirmation, setSmsConfirmation] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');
  const recognitionRef = useRef(null);

  const parsed = useMemo(() => parseSmsOrVoice(messageText), [messageText]);
  const pickupStop = CORRIDOR_STOPS.find((s) => s.key === parsed.pickupKey);
  const dropStop = CORRIDOR_STOPS.find((s) => s.key === parsed.dropKey);

  if (!isOpen) return null;

  const SpeechRecognition =
    typeof window !== 'undefined'
      ? window.SpeechRecognition || window.webkitSpeechRecognition
      : null;

  const handleToggleVoice = () => {
    setVoiceWarning('');
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    if (!SpeechRecognition) {
      setVoiceWarning(t('voiceNotSupported'));
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = lang === 'hi' ? 'hi-IN' : 'en-IN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript || '';
      if (transcript) {
        setMessageText(transcript);
      }
      setListening(false);
    };
    recognition.onerror = () => {
      setListening(false);
      setVoiceWarning(t('voiceNotSupported'));
    };
    recognition.onend = () => {
      setListening(false);
    };

    recognitionRef.current = recognition;
    setListening(true);
    recognition.start();
  };

  const handleSubmitSms = async () => {
    if (!pickupStop || !dropStop) return;
    setErrorMsg('');
    setSmsConfirmation(null);
    setSubmitting(true);

    try {
      const deadlineIso = new Date(Date.now() + 24 * 3600 * 1000).toISOString();
      const createdLoad = await onCreateLoad({
        customer_id: CUSTOMER_PRESETS[0].id,
        pickup_name: pickupStop.name,
        pickup_lat: pickupStop.lat,
        pickup_lng: pickupStop.lng,
        drop_name: dropStop.name,
        drop_lat: dropStop.lat,
        drop_lng: dropStop.lng,
        goods_type: parsed.goodsType,
        weight_kg: parsed.weightKg,
        volume_m3: parsed.volumeM3,
        deadline: deadlineIso,
      });

      const matchRes = await onFindMatches(createdLoad.id);
      const topMatch = matchRes?.matches?.[0];

      if (topMatch) {
        const bookingRes = await onBookMatch({
          tripId: topMatch.trip.id,
          requestId: createdLoad.id,
        });
        const b = bookingRes.booking;
        const smsText =
          lang === 'hi'
            ? `बुकिंग कन्फर्म #${b.id}: ${parsed.weightKg}kg ${t(`goods_${parsed.goodsType}`)} (${pickupStop.name} -> ${dropStop.name})। वाहन: ${topMatch.trip.vehicle_type}। किराया: ₹${b.cost_share}। डिलीवरी OTP: ${b.delivery_otp}।`
            : `BOOKING CONFIRMED #${b.id}: ${parsed.weightKg}kg ${parsed.goodsType} (${pickupStop.name} -> ${dropStop.name}). Vehicle: ${topMatch.trip.vehicle_type}. Cost: Rs.${b.cost_share}. Delivery OTP: ${b.delivery_otp}.`;

        setSmsConfirmation({
          offline: false,
          body: smsText,
        });
      } else {
        const smsText =
          lang === 'hi'
            ? `लोड दर्ज #${createdLoad.id}: ${parsed.weightKg}kg ${t(`goods_${parsed.goodsType}`)} (${pickupStop.name} -> ${dropStop.name})। वाहन मिलते ही अगला SMS भेजा जाएगा।`
            : `LOAD REGISTERED #${createdLoad.id}: ${parsed.weightKg}kg ${parsed.goodsType} (${pickupStop.name} -> ${dropStop.name}). We will SMS you once a vehicle matches.`;
        setSmsConfirmation({
          offline: false,
          body: smsText,
        });
      }
    } catch {
      const mockOtp = String(Math.floor(1000 + Math.random() * 9000));
      const offlineSms =
        lang === 'hi'
          ? `[ऑफ़लाइन कतार] लोड प्राप्त: ${parsed.weightKg}kg ${t(`goods_${parsed.goodsType}`)} (${pickupStop.name} -> ${dropStop.name})। अस्थायी OTP: ${mockOtp}। नेटवर्क आने पर सिंक होगा।`
          : `[QUEUED OFFLINE] Load received: ${parsed.weightKg}kg ${parsed.goodsType} (${pickupStop.name} -> ${dropStop.name}). Ref OTP: ${mockOtp}. Will sync when online.`;
      setSmsConfirmation({
        offline: true,
        body: offlineSms,
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="drawer-backdrop" role="dialog" aria-modal="true">
      <aside className="drawer-panel">
        <div className="section-head">
          <h2>{t('smsDrawerTitle')}</h2>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            {t('smsClose')}
          </button>
        </div>

        <p className="muted">{t('smsDrawerDesc')}</p>

        <div className="pill-group">
          <button
            type="button"
            className={`pill ${mode === 'sms' ? 'pill-active' : ''}`}
            onClick={() => setMode('sms')}
          >
            {t('modeSms')}
          </button>
          <button
            type="button"
            className={`pill ${mode === 'voice' ? 'pill-active' : ''}`}
            onClick={() => setMode('voice')}
          >
            {t('modeVoice')}
          </button>
        </div>

        {mode === 'voice' && (
          <div className="voice-controls">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleToggleVoice}
            >
              {listening ? t('stopVoice') : t('startVoice')}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() =>
                setMessageText(
                  lang === 'hi'
                    ? 'बुकिंग सीहोर से इंदौर सब्जी 200 किलो'
                    : 'BOOK SEHORE TO INDORE VEGETABLES 180KG'
                )
              }
            >
              {t('simulateVoiceBtn')}
            </button>
            {listening && <p className="hint">{t('listeningVoice')}</p>}
            {voiceWarning && <div className="alert alert-error">{voiceWarning}</div>}
          </div>
        )}

        <div className="sample-block">
          <span className="hint">{t('quickSamples')}:</span>
          <div className="sample-chips">
            {SAMPLE_MESSAGES.map((sample) => (
              <button
                key={sample}
                type="button"
                className="pill"
                onClick={() => setMessageText(sample)}
              >
                {sample}
              </button>
            ))}
          </div>
        </div>

        <label className="field">
          <span>{t('smsInputLabel')}</span>
          <textarea
            rows={3}
            value={messageText}
            placeholder={t('smsPlaceholder')}
            onChange={(e) => setMessageText(e.target.value)}
          />
        </label>

        <div className="parsed-box">
          <strong>{t('parsedPreviewTitle')}</strong>
          <div className="meta-grid">
            <span>
              {t('pickupHub')}: <strong>{pickupStop?.name}</strong>
            </span>
            <span>
              {t('dropHub')}: <strong>{dropStop?.name}</strong>
            </span>
            <span>
              {t('goodsType')}: <strong>{t(`goods_${parsed.goodsType}`)}</strong>
            </span>
            <span>
              {t('weightKg')}: <strong>{parsed.weightKg} kg</strong> ({parsed.volumeM3} m³)
            </span>
          </div>
        </div>

        <button
          type="button"
          className="btn btn-primary btn-block"
          disabled={submitting}
          onClick={handleSubmitSms}
        >
          {submitting ? t('processingSms') : t('submitSmsBooking')}
        </button>

        {errorMsg && <div className="alert alert-error">{errorMsg}</div>}

        {smsConfirmation && (
          <div className="sms-preview">
            <div className="sms-preview-head">
              <strong>{t('smsConfirmationTitle')}</strong>
              <span>{t('smsFrom')}</span>
              <span>{t('smsTo')}</span>
            </div>
            <p className="sms-preview-body">{smsConfirmation.body}</p>
            {smsConfirmation.offline && (
              <p className="hint">{t('smsOfflineNotice')}</p>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}
