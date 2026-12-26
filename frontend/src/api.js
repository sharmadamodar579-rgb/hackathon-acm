function normalizeApiBaseUrl(rawUrl) {
  if (!rawUrl) {
    return import.meta.env.DEV ? 'http://127.0.0.1:5000' : '';
  }
  const trimmed = rawUrl.trim().replace(/\/+$/, '');
  if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) {
    return trimmed;
  }
  return `https://${trimmed}`;
}

const API_BASE_URL = normalizeApiBaseUrl(import.meta.env.VITE_API_URL);

async function apiRequest(path, options = {}) {
  const timeoutMs = options.timeoutMs ?? 35000;
  const controller = new AbortController();
  const timerId = setTimeout(() => controller.abort(), timeoutMs);

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
      ...options,
      signal: controller.signal,
    });
  } catch (err) {
    if (err && err.name === 'AbortError') {
      throw new Error('Server took too long to respond (Render may still be waking up). Please try again.');
    }
    throw err;
  } finally {
    clearTimeout(timerId);
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { raw: text };
    }
  }

  if (!response.ok) {
    const message = (data && data.error) || `Request failed (HTTP ${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    error.data = data;
    throw error;
  }

  return data;
}

export function getApiBaseUrl() {
  if (API_BASE_URL) return API_BASE_URL;
  return typeof window !== 'undefined' ? window.location.origin : '';
}

export function checkHealth() {
  return apiRequest('/health');
}

export function fetchTrips({ isReturnTrip, status } = {}) {
  const params = new URLSearchParams();
  if (typeof isReturnTrip === 'boolean') {
    params.set('is_return_trip', String(isReturnTrip));
  }
  if (status) {
    params.set('status', status);
  }
  const qs = params.toString();
  return apiRequest(`/api/trips${qs ? `?${qs}` : ''}`);
}

export function createTrip(payload) {
  return apiRequest('/api/trips', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchLoads({ status, customerId } = {}) {
  const params = new URLSearchParams();
  if (status) {
    params.set('status', status);
  }
  if (customerId != null) {
    params.set('customer_id', String(customerId));
  }
  const qs = params.toString();
  return apiRequest(`/api/loads${qs ? `?${qs}` : ''}`);
}

export function createLoad(payload) {
  return apiRequest('/api/loads', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchLoadMatches(loadId) {
  return apiRequest(`/api/loads/${loadId}/matches`);
}

export function createBooking({ tripId, requestId }) {
  return apiRequest('/api/bookings', {
    method: 'POST',
    body: JSON.stringify({ trip_id: tripId, request_id: requestId }),
  });
}

export function updateBookingStatus(bookingId, { status, deliveryOtp }) {
  const body = { status };
  if (deliveryOtp !== undefined && deliveryOtp !== '') {
    body.delivery_otp = deliveryOtp;
  }
  return apiRequest(`/api/bookings/${bookingId}/status`, {
    method: 'PATCH',
    body: JSON.stringify(body),
  });
}

export function fetchBookings({ tripId, requestId, status } = {}) {
  const params = new URLSearchParams();
  if (tripId != null) params.set('trip_id', String(tripId));
  if (requestId != null) params.set('request_id', String(requestId));
  if (status) params.set('status', status);
  const qs = params.toString();
  return apiRequest(`/api/bookings${qs ? `?${qs}` : ''}`);
}

export function cancelBooking(bookingId) {
  return apiRequest(`/api/bookings/${bookingId}/cancel`, {
    method: 'POST',
  });
}

export function rateBooking(bookingId, { score, comment, raterId }) {
  const body = { score: Number(score) };
  if (comment) body.comment = comment;
  if (raterId != null) body.rater_id = Number(raterId);
  return apiRequest(`/api/bookings/${bookingId}/rating`, {
    method: 'POST',
    body: JSON.stringify(body),
  });
}

export function requestOtp({ phone }) {
  return apiRequest('/api/auth/request-otp', {
    method: 'POST',
    body: JSON.stringify({ phone }),
  });
}

export function verifyOtp({ phone, otp, role, name, language }) {
  return apiRequest('/api/auth/verify-otp', {
    method: 'POST',
    body: JSON.stringify({ phone, otp, role, name, language }),
  });
}

export function submitDriverKyc(driverId, { licenceNumber, vehicleRcNumber }) {
  return apiRequest(`/api/drivers/${driverId}/kyc`, {
    method: 'POST',
    body: JSON.stringify({
      licence_number: licenceNumber,
      vehicle_rc_number: vehicleRcNumber,
    }),
  });
}

export function fetchMetrics() {
  return apiRequest('/api/metrics');
}
