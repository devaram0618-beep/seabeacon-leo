import { useEffect, useRef } from "react";
import L from "leaflet";
import coastline from "../data/coastline.json";
import type { FixRow, ForecastResponse, TrackRow } from "../types";

interface Props {
  dopplerFix: FixRow | null;
  gnssFix: FixRow | null;
  track: TrackRow[];
  forecast: ForecastResponse["forecast"] | null;
  showCandidates: boolean;
}

const POLY_COLORS: Record<string, { color: string; fillOpacity: number }> = {
  "0.5": { color: "#f97316", fillOpacity: 0.34 },
  "0.9": { color: "#eab308", fillOpacity: 0.2 },
  "0.95": { color: "#38bdf8", fillOpacity: 0.12 },
};

export function SarMap({ dopplerFix, gnssFix, track, forecast, showCandidates }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const overlayRef = useRef<L.LayerGroup | null>(null);
  const fittedRef = useRef(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center: [13.0, 82.0],
      zoom: 7,
      zoomControl: true,
      attributionControl: true,
    });
    // Offline bundled Natural Earth 50m coastline (zero CDN tile requests)
    L.geoJSON(coastline as unknown as GeoJSON.GeoJsonObject, {
      style: {
        color: "#475569",
        weight: 1.2,
        fillColor: "#1e293b",
        fillOpacity: 1,
      },
    }).addTo(map);
    // Subtle lat/lon graticule lines for offshore spatial awareness
    for (let lat = -10; lat <= 30; lat += 2) {
      L.polyline(
        [
          [lat, 60],
          [lat, 100],
        ],
        { color: "#1e3a5f", weight: 0.6, dashArray: "3 5", opacity: 0.5 }
      ).addTo(map);
    }
    for (let lon = 60; lon <= 100; lon += 2) {
      L.polyline(
        [
          [-10, lon],
          [30, lon],
        ],
        { color: "#1e3a5f", weight: 0.6, dashArray: "3 5", opacity: 0.5 }
      ).addTo(map);
    }
    map.attributionControl.setPrefix("Offline Natural Earth 50m");
    overlayRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      overlayRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = overlayRef.current;
    if (!map || !group) return;
    group.clearLayers();

    const focusPoints: L.LatLngExpression[] = [];

    // 50/90/95% KDE highest-density search-area polygons (draw largest first)
    if (forecast?.geojson?.features) {
      const sorted = [...forecast.geojson.features].sort(
        (a, b) => Number(b.properties?.prob ?? 0) - Number(a.properties?.prob ?? 0)
      );
      for (const feat of sorted) {
        const probKey = String(feat.properties?.prob ?? "");
        const st = POLY_COLORS[probKey] ?? { color: "#38bdf8", fillOpacity: 0.14 };
        L.geoJSON(feat as GeoJSON.GeoJsonObject, {
          style: {
            color: st.color,
            weight: probKey === "0.5" ? 2 : 1.3,
            fillColor: st.color,
            fillOpacity: st.fillOpacity,
          },
        })
          .bindTooltip(`${Math.round(Number(probKey) * 100)}% HDR · ${Number(feat.properties?.area_km2 ?? 0).toFixed(2)} km²`)
          .addTo(group);
      }
    }

    // EKF drift trajectory polyline
    if (track.length >= 2) {
      const latlngs: L.LatLngExpression[] = track.map((pt) => [pt.lat, pt.lon]);
      L.polyline(latlngs, { color: "#22d3ee", weight: 2.5, opacity: 0.9 }).addTo(group);
      const last = track[track.length - 1];
      L.circleMarker([last.lat, last.lon], {
        radius: 5,
        color: "#083344",
        fillColor: "#22d3ee",
        fillOpacity: 1,
        weight: 2,
      })
        .bindTooltip(`EKF Track End (${last.lat.toFixed(4)}, ${last.lon.toFixed(4)})`)
        .addTo(group);
      focusPoints.push([last.lat, last.lon]);
    }

    // Full 2x2 Doppler covariance ellipse (95%)
    const dopRing = dopplerFix?.quality?.ellipse_95 as [number, number][] | undefined;
    if (dopRing && dopRing.length > 2) {
      L.polygon(
        dopRing.map(([lon, lat]) => [lat, lon]),
        {
          color: "#a78bfa",
          weight: 2,
          fillColor: "#a78bfa",
          fillOpacity: 0.16,
        }
      )
        .bindTooltip("Blind Doppler 95% 2×2 Ellipse")
        .addTo(group);
    }

    // GNSS fix marker
    if (gnssFix) {
      L.circleMarker([gnssFix.lat, gnssFix.lon], {
        radius: 6,
        color: "#ecfdf5",
        fillColor: "#10b981",
        fillOpacity: 1,
        weight: 2,
      })
        .bindTooltip(`GNSS/SIM Fix: ${gnssFix.lat.toFixed(4)}, ${gnssFix.lon.toFixed(4)}`)
        .addTo(group);
      focusPoints.push([gnssFix.lat, gnssFix.lon]);
    }

    // Blind Doppler fix marker
    if (dopplerFix) {
      L.circleMarker([dopplerFix.lat, dopplerFix.lon], {
        radius: 7,
        color: "#f5f3ff",
        fillColor: "#8b5cf6",
        fillOpacity: 1,
        weight: 2,
      })
        .bindTooltip(
          `Blind Doppler Fix: ${dopplerFix.lat.toFixed(4)}, ${dopplerFix.lon.toFixed(4)} | σ_a=${Math.round(
            dopplerFix.sig_along_m
          )}m, σ_c=${Math.round(dopplerFix.sig_cross_m)}m`
        )
        .addTo(group);
      focusPoints.push([dopplerFix.lat, dopplerFix.lon]);
    }

    // A/B mirror candidates (when no prior fix exists)
    if (showCandidates && dopplerFix?.quality?.ab_no_prior) {
      const ab = dopplerFix.quality.ab_no_prior as { a: [number, number]; b: [number, number]; separation_km: number };
      for (const [label, pt, color] of [
        ["Candidate A", ab.a, "#a855f7"],
        ["Candidate B (Mirror)", ab.b, "#f43f5e"],
      ] as const) {
        L.circleMarker(pt, {
          radius: 8,
          color,
          fillColor: "transparent",
          weight: 2.5,
          dashArray: "4 3",
        })
          .bindTooltip(`${label} (${ab.separation_km.toFixed(0)} km apart)`)
          .addTo(group);
        focusPoints.push(pt);
      }
      L.polyline([ab.a, ab.b], { color: "#f43f5e", weight: 1.2, dashArray: "6 6", opacity: 0.7 }).addTo(group);
    }

    if (!fittedRef.current && focusPoints.length > 0) {
      const bounds = L.latLngBounds(focusPoints);
      if (showCandidates) {
        map.fitBounds(bounds.pad(0.25));
      } else {
        map.setView(focusPoints[0], 10);
      }
      fittedRef.current = true;
    }
  }, [dopplerFix, gnssFix, track, forecast, showCandidates]);

  return <div ref={containerRef} className="sar-map" />;
}
