import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { CORRIDOR_STOPS, formatMetric, formatShortDateTime } from '../corridorPresets';
import { translate } from '../i18n';

export default function CorridorDashboard({ lang, initialLoading, trips, loads }) {
  const t = (key, vars) => translate(lang, key, vars);
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const layerGroupRef = useRef(null);
  const [layerFilter, setLayerFilter] = useState('all');

  useEffect(() => {
    if (!mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [22.98, 76.63],
      zoom: 8,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapInstanceRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapInstanceRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const group = layerGroupRef.current;
    const map = mapInstanceRef.current;
    if (!group || !map) return;

    group.clearLayers();
    const bounds = [];

    CORRIDOR_STOPS.forEach((hub) => {
      bounds.push([hub.lat, hub.lng]);
      L.circleMarker([hub.lat, hub.lng], {
        radius: 5,
        color: '#374151',
        fillColor: '#ffffff',
        fillOpacity: 1,
        weight: 2,
      })
        .bindPopup(`<strong>${hub.name}</strong>`)
        .addTo(group);
    });

    const showTrips =
      layerFilter === 'all' || layerFilter === 'trips' || layerFilter === 'return';
    const showLoads = layerFilter === 'all' || layerFilter === 'loads';

    if (showTrips) {
      const filteredTrips =
        layerFilter === 'return' ? trips.filter((tr) => tr.is_return_trip) : trips;

      filteredTrips.forEach((trip) => {
        const origin = [trip.origin_lat, trip.origin_lng];
        const dest = [trip.dest_lat, trip.dest_lng];
        bounds.push(origin, dest);
        const color = trip.is_return_trip ? '#0f766e' : '#1f4e3d';

        L.polyline([origin, dest], {
          color,
          weight: 4,
          opacity: 0.8,
          dashArray: trip.is_return_trip ? '7 6' : undefined,
        })
          .bindPopup(
            `<strong>Trip #${trip.id} (${trip.vehicle_type || 'Vehicle'})</strong><br/>` +
              `${trip.origin_name} &rarr; ${trip.dest_name}<br/>` +
              `${trip.free_weight_kg} kg / ${trip.free_volume_m3} m³`
          )
          .addTo(group);

        L.circleMarker(origin, {
          radius: 7,
          color,
          fillColor: color,
          fillOpacity: 0.9,
          weight: 2,
        })
          .bindPopup(`Trip #${trip.id}: ${trip.origin_name}`)
          .addTo(group);
      });
    }

    if (showLoads) {
      loads.forEach((load) => {
        const pickup = [load.pickup_lat, load.pickup_lng];
        const drop = [load.drop_lat, load.drop_lng];
        bounds.push(pickup, drop);

        const loadColor =
          load.status === 'delivered'
            ? '#15803d'
            : load.status === 'pending'
              ? '#b45309'
              : '#2563eb';

        L.polyline([pickup, drop], {
          color: loadColor,
          weight: 2,
          opacity: 0.65,
          dashArray: '3 5',
        }).addTo(group);

        L.circleMarker(pickup, {
          radius: 6,
          color: loadColor,
          fillColor: loadColor,
          fillOpacity: 0.85,
          weight: 2,
        })
          .bindPopup(
            `<strong>Load #${load.id} (${load.status})</strong><br/>` +
              `${load.pickup_name} &rarr; ${load.drop_name}<br/>` +
              `${load.goods_type}: ${load.weight_kg} kg / ${load.volume_m3} m³`
          )
          .addTo(group);
      });
    }

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 10 });
    }
  }, [trips, loads, layerFilter]);

  const totalFreeKg = trips.reduce((sum, tr) => sum + Number(tr.free_weight_kg || 0), 0);
  const returnCount = trips.filter((tr) => tr.is_return_trip).length;
  const pooledLoadsCount = loads.filter((l) => l.status !== 'pending').length;

  return (
    <div className="view-stack">
      <section className="stats-row">
        <div className="stat-tile">
          <span className="stat-value">{trips.length}</span>
          <span className="stat-label">{t('statActiveTrips')}</span>
        </div>
        <div className="stat-tile">
          <span className="stat-value">{returnCount}</span>
          <span className="stat-label">{t('statReturnTrips')}</span>
        </div>
        <div className="stat-tile">
          <span className="stat-value">{pooledLoadsCount}</span>
          <span className="stat-label">{t('statPooledLoads')}</span>
        </div>
        <div className="stat-tile">
          <span className="stat-value">{totalFreeKg.toFixed(0)} kg</span>
          <span className="stat-label">{t('statFreeCapacity')}</span>
        </div>
      </section>

      <section className="card">
        <div className="section-head">
          <h2>{t('corridorMapTitle')}</h2>
          <div className="pill-group">
            {[
              ['all', t('filterAll')],
              ['trips', t('filterTrips')],
              ['return', t('filterReturn')],
              ['loads', t('filterLoads')],
            ].map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`pill ${layerFilter === key ? 'pill-active' : ''}`}
                onClick={() => setLayerFilter(key)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div ref={mapContainerRef} className="corridor-map" />

        <div className="map-legend">
          <span>
            <i className="dot dot-trip" /> {t('legendOutbound')}
          </span>
          <span>
            <i className="dot dot-return" /> {t('legendReturn')}
          </span>
          <span>
            <i className="dot dot-pending" /> {t('legendPending')}
          </span>
          <span>
            <i className="dot dot-pooled" /> {t('legendPooled')}
          </span>
        </div>
      </section>

      <section className="card">
        <div className="section-head">
          <h2>{t('activeCorridorTrips', { count: trips.length })}</h2>
        </div>
        {initialLoading && trips.length === 0 ? (
          <p className="loading-state">{t('loadingData')}</p>
        ) : trips.length === 0 ? (
          <p className="empty-state">{t('noTripsYet')}</p>
        ) : (
          <div className="item-list">
            {trips.map((trip) => (
              <div key={trip.id} className="item-card compact">
                <div className="item-top">
                  <strong>
                    Trip #{trip.id} · {trip.origin_name} &rarr; {trip.dest_name}
                  </strong>
                  {trip.is_return_trip ? (
                    <span className="badge badge-teal">{t('badgeReturn')}</span>
                  ) : (
                    <span className="badge badge-green">{t('badgeActive')}</span>
                  )}
                </div>
                <div className="meta-grid">
                  <span>{trip.vehicle_type}</span>
                  <span>
                    {t('freeCapLabel')}: {formatMetric(trip.free_weight_kg)} kg / {formatMetric(trip.free_volume_m3)} m³
                  </span>
                  <span>
                    {t('departsLabel')}: {formatShortDateTime(trip.departure_time)}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-head">
          <h2>{t('corridorLoads', { count: loads.length })}</h2>
        </div>
        {initialLoading && loads.length === 0 ? (
          <p className="loading-state">{t('loadingData')}</p>
        ) : loads.length === 0 ? (
          <p className="empty-state">{t('noLoadsYet')}</p>
        ) : (
          <div className="item-list">
            {loads.map((load) => (
              <div key={load.id} className="item-card compact">
                <div className="item-top">
                  <strong>
                    #{load.id} · {load.pickup_name} &rarr; {load.drop_name}
                  </strong>
                  <span className={`badge badge-status-${load.status}`}>
                    {t(`status_${load.status}`)}
                  </span>
                </div>
                <div className="meta-grid">
                  <span>
                    {t(`goods_${load.goods_type}`)} ({load.weight_kg} kg / {load.volume_m3} m³)
                  </span>
                  <span>
                    {t('dueLabel')}: {formatShortDateTime(load.deadline)}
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
