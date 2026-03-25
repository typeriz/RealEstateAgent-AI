export interface GeocodeResult {
  lat: number;
  lon: number;
  label: string;
}

const geocodeCache = new Map<string, Promise<GeocodeResult | null>>();

function normalizeAddress(address: string) {
  return address.trim().toLowerCase();
}

export function getOpenStreetMapSearchUrl(address: string) {
  return `https://www.openstreetmap.org/search?query=${encodeURIComponent(address)}`;
}

export function getMapillaryUrl(lat: number, lon: number) {
  return `https://www.mapillary.com/app/?lat=${lat}&lng=${lon}&z=17&focus=map`;
}

export function getOpenStreetMapEmbedUrl(lat: number, lon: number, delta = 0.0045) {
  const left = lon - delta;
  const right = lon + delta;
  const top = lat + delta;
  const bottom = lat - delta;

  return `https://www.openstreetmap.org/export/embed.html?bbox=${left}%2C${bottom}%2C${right}%2C${top}&layer=mapnik&marker=${lat}%2C${lon}`;
}

export async function geocodeAddress(address: string): Promise<GeocodeResult | null> {
  const normalized = normalizeAddress(address);
  if (!normalized) {
    return null;
  }

  const cached = geocodeCache.get(normalized);
  if (cached) {
    return cached;
  }

  const request = fetch(
    `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${encodeURIComponent(address)}`,
    {
      headers: {
        Accept: 'application/json',
      },
    }
  )
    .then(async (response) => {
      if (!response.ok) {
        return null;
      }

      const payload = (await response.json()) as Array<{
        lat: string;
        lon: string;
        display_name: string;
      }>;

      const match = payload[0];
      if (!match) {
        return null;
      }

      return {
        lat: Number(match.lat),
        lon: Number(match.lon),
        label: match.display_name,
      };
    })
    .catch(() => null);

  geocodeCache.set(normalized, request);
  return request;
}
