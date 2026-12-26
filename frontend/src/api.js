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
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });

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
