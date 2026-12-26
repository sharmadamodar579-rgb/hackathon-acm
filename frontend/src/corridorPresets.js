export const CORRIDOR_STOPS = [
  {
    key: 'bhopal',
    name: 'Bhopal Krishi Upaj Mandi',
    lat: 23.2599,
    lng: 77.4126,
  },
  {
    key: 'sehore',
    name: 'Sehore Mandi Gate',
    lat: 23.2032,
    lng: 77.0844,
  },
  {
    key: 'ashta',
    name: 'Ashta Bypass Chowk',
    lat: 23.0218,
    lng: 76.7219,
  },
  {
    key: 'dewas',
    name: 'Dewas Industrial Area',
    lat: 22.9676,
    lng: 76.0534,
  },
  {
    key: 'indore',
    name: 'Indore Choithram Mandi',
    lat: 22.7196,
    lng: 75.8577,
  },
];

export const CUSTOMER_PRESETS = [
  { id: 1, label: 'Ramesh Patidar (Farmer · Sehore)' },
  { id: 2, label: 'Harish Parmar (Farmer · Ashta)' },
  { id: 3, label: 'Malwa Kirana & Seeds (Business · Ashta)' },
];

export const VEHICLE_PRESETS = [
  {
    id: 1,
    label: 'Tata Ace Gold · Suresh Verma (750 kg / 4.5 m³)',
    maxWeightKg: 750,
    maxVolumeM3: 4.5,
  },
  {
    id: 2,
    label: 'Mahindra Bolero Pik-Up · Vikram Rajput (1500 kg / 7.5 m³)',
    maxWeightKg: 1500,
    maxVolumeM3: 7.5,
  },
  {
    id: 3,
    label: 'Eicher Pro 2049 · Suresh Verma (2500 kg / 14.0 m³)',
    maxWeightKg: 2500,
    maxVolumeM3: 14.0,
  },
];

export const GOODS_TYPES = [
  { value: 'vegetables', label: 'Vegetables / Fresh Produce' },
  { value: 'grain', label: 'Grain / Pulses' },
  { value: 'fertilizer', label: 'Fertilizer / Seeds' },
  { value: 'packaged', label: 'Packaged Goods' },
  { value: 'dairy', label: 'Dairy' },
  { value: 'agri_inputs', label: 'Agri Inputs' },
];

export function defaultDateTimeLocal(hoursFromNow = 24) {
  const dt = new Date(Date.now() + hoursFromNow * 3600 * 1000);
  const offsetMs = dt.getTimezoneOffset() * 60000;
  return new Date(dt.getTime() - offsetMs).toISOString().slice(0, 16);
}

export function formatShortDateTime(isoString) {
  if (!isoString) return '—';
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatMetric(value) {
  const num = Number(value);
  if (Number.isNaN(num)) return String(value ?? '0');
  return String(Number(num.toFixed(2)));
}
