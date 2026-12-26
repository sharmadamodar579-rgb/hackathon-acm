import { translate } from '../i18n';

export default function MetricsView({ lang, initialLoading, metrics, onRefresh }) {
  const t = (key, vars) => translate(lang, key, vars);
  const data = metrics || {
    avg_capacity_utilization_pct: 0,
    fleet_utilization_pct: 0,
    baseline_utilization_pct: 35,
    pooled_trips_count: 0,
    total_active_trips: 0,
    total_customer_cost_saved: 0,
    solo_truck_cost: 0,
    pooled_cost: 0,
    cost_savings_pct: 0,
    return_trip_utilization_pct: 0,
    total_return_trips: 0,
    loaded_return_trips: 0,
    estimated_fuel_saved_liters: 0,
    estimated_co2_saved_kg: 0,
    avoided_distance_km: 0,
    consolidated_bookings_count: 0,
    per_trip_comparison: [],
  };

  const maxOverallCost = Math.max(data.solo_truck_cost, data.pooled_cost, 1);
  const soloWidthPct = Math.round((data.solo_truck_cost / maxOverallCost) * 100);
  const pooledWidthPct = Math.round((data.pooled_cost / maxOverallCost) * 100);

  return (
    <div className="view-stack">
      <section className="card">
        <div className="section-head">
          <div>
            <h2>{t('metricsTitle')}</h2>
            <span className="hint">{t('metricsSubtitle')}</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onRefresh}
          >
            {t('sync')}
          </button>
        </div>

        {initialLoading && !metrics ? (
          <p className="loading-state">{t('metricsLoading')}</p>
        ) : (
          <div className="kpi-grid">
            <article className="kpi-card">
              <span className="kpi-title">{t('kpiCapacityTitle')}</span>
              <strong className="kpi-value">
                {data.avg_capacity_utilization_pct}%
              </strong>
              <span className="kpi-sub">
                {t('kpiCapacitySub', {
                  baseline: data.baseline_utilization_pct,
                  pooled: data.pooled_trips_count,
                  total: data.total_active_trips,
                })}
              </span>
            </article>

            <article className="kpi-card">
              <span className="kpi-title">{t('kpiCostSavedTitle')}</span>
              <strong className="kpi-value">
                Rs. {data.total_customer_cost_saved}
              </strong>
              <span className="kpi-sub">
                {t('kpiCostSavedSub', {
                  pct: data.cost_savings_pct,
                  count: data.consolidated_bookings_count,
                })}
              </span>
            </article>

            <article className="kpi-card">
              <span className="kpi-title">{t('kpiReturnTitle')}</span>
              <strong className="kpi-value">
                {data.return_trip_utilization_pct}%
              </strong>
              <span className="kpi-sub">
                {t('kpiReturnSub', {
                  loaded: data.loaded_return_trips,
                  total: data.total_return_trips,
                })}
              </span>
            </article>

            <article className="kpi-card">
              <span className="kpi-title">{t('kpiCo2Title')}</span>
              <strong className="kpi-value">
                {data.estimated_co2_saved_kg} kg CO₂
              </strong>
              <span className="kpi-sub">
                {t('kpiCo2Sub', {
                  fuel: data.estimated_fuel_saved_liters,
                  km: data.avoided_distance_km,
                })}
              </span>
            </article>
          </div>
        )}
      </section>

      <section className="card">
        <div className="section-head">
          <h2>{t('chartTitle')}</h2>
          <span className="badge badge-green">
            {t('netSavingsLabel', { saved: data.total_customer_cost_saved })}
          </span>
        </div>

        {data.solo_truck_cost <= 0 ? (
          <p className="empty-state">{t('noPooledTripsChartHint')}</p>
        ) : (
          <div className="chart-stack">
            <div className="bar-group">
              <div className="bar-label-row">
                <span>{t('soloTruckBar')}</span>
                <strong>Rs. {data.solo_truck_cost}</strong>
              </div>
              <div className="bar-track">
                <div
                  className="bar-fill bar-solo"
                  style={{ width: `${soloWidthPct}%` }}
                />
              </div>
            </div>

            <div className="bar-group">
              <div className="bar-label-row">
                <span>{t('pooledCostBar')}</span>
                <strong>Rs. {data.pooled_cost}</strong>
              </div>
              <div className="bar-track">
                <div
                  className="bar-fill bar-pooled"
                  style={{ width: `${pooledWidthPct}%` }}
                />
              </div>
            </div>

            {data.per_trip_comparison && data.per_trip_comparison.length > 0 && (
              <div className="per-trip-chart">
                <h3>{t('perTripChartTitle')}</h3>
                {data.per_trip_comparison.map((item) => {
                  const rowMax = Math.max(item.solo_cost, item.pooled_cost, 1);
                  return (
                    <div key={item.trip_id} className="trip-bar-card">
                      <div className="bar-label-row">
                        <span>
                          Trip #{item.trip_id} · {item.route}
                        </span>
                        <span className="muted">
                          {item.bookings_count} loads · {item.utilization_pct}% full
                        </span>
                      </div>
                      <div className="mini-bar-row">
                        <span className="mini-tag">Solo</span>
                        <div className="bar-track compact">
                          <div
                            className="bar-fill bar-solo"
                            style={{
                              width: `${Math.round((item.solo_cost / rowMax) * 100)}%`,
                            }}
                          />
                        </div>
                        <span className="mini-val">Rs. {item.solo_cost}</span>
                      </div>
                      <div className="mini-bar-row">
                        <span className="mini-tag">Pooled</span>
                        <div className="bar-track compact">
                          <div
                            className="bar-fill bar-pooled"
                            style={{
                              width: `${Math.round((item.pooled_cost / rowMax) * 100)}%`,
                            }}
                          />
                        </div>
                        <span className="mini-val">Rs. {item.pooled_cost}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
