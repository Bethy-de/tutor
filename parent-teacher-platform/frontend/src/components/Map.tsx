import { divIcon } from "leaflet";
import { useEffect } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";

const TILES = import.meta.env.VITE_TILE_URL || "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ADDIS: [number, number] = [9.0108, 38.7613];
const pin = divIcon({ className: "", html: '<div class="pin"></div>', iconSize: [22, 22], iconAnchor: [11, 26] });
type Point = { latitude: number; longitude: number };

function Clicks({ onPick }: { onPick: (p: Point) => void }) {
  useMapEvents({ click: (e) => onPick({ latitude: e.latlng.lat, longitude: e.latlng.lng }) });
  return null;
}
function Follow({ point }: { point: Point | null }) {
  const map = useMap();
  useEffect(() => { if (point) map.setView([point.latitude, point.longitude], Math.max(map.getZoom(), 15), { animate: false }); }, [point, map]);
  return null;
}

export default function LocationMap({ point, onPick }: { point: Point | null; onPick?: (p: Point) => void }) {
  return (
    <MapContainer zoomAnimation={false} center={point ? [point.latitude, point.longitude] : ADDIS} zoom={point ? 15 : 12} className="h-72 w-full rounded-lg border border-rule">
      <TileLayer url={TILES} attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' />
      {point && <Marker position={[point.latitude, point.longitude]} icon={pin} />}
      {onPick && <Clicks onPick={onPick} />}
      <Follow point={point} />
    </MapContainer>
  );
}
