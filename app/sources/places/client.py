"""Cliente da Google Places API (New) — Seção 3.

Princípios:
- **Inerte por padrão**: nenhuma chamada de rede acontece enquanto não houver
  `paid_sources_enabled=True`, `google_places_enabled=True` e `google_maps_api_key`.
- **Field Masks** para reduzir custo (só pede os campos necessários).
- **Separação de uso**: campos armazenáveis para fins de contato comercial vs.
  campos apenas exibíveis sob os termos do Google (não entram na base exportável).
- **Controle de cota/orçamento**: limite diário configurável; o chamador registra
  o consumo. O Google Places NÃO é dependência obrigatória do sistema.

Validar a integração de ponta a ponta somente após a chave ser fornecida.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.config import get_settings

PLACES_BASE = "https://places.googleapis.com/v1"

# Campos cujo armazenamento/uso é compatível com contato comercial legítimo.
STORABLE_FIELDS = (
    "id", "displayName", "formattedAddress", "nationalPhoneNumber",
    "internationalPhoneNumber", "websiteUri", "primaryType", "businessStatus",
    "addressComponents",
)
# Campos apenas exibíveis sob os termos do Google — NÃO vão para a base exportável.
DISPLAY_ONLY_FIELDS = (
    "rating", "userRatingCount", "reviews", "photos", "currentOpeningHours",
)


class PlacesDisabled(RuntimeError):
    """Levantada quando se tenta usar o conector sem autorização/chave."""


@dataclass
class PlacesClient:
    def enabled(self) -> bool:
        s = get_settings()
        return bool(
            s.paid_sources_enabled and s.google_places_enabled and s.google_maps_api_key
        )

    def _guard(self):
        s = get_settings()
        if not (s.paid_sources_enabled and s.google_places_enabled and s.google_maps_api_key):
            raise PlacesDisabled(
                "Google Places inerte: requer paid_sources_enabled, "
                "google_places_enabled e google_maps_api_key."
            )
        return s

    def _headers(self, mask: tuple[str, ...], *, prefix: str = "places.") -> dict:
        s = self._guard()
        return {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": s.google_maps_api_key,
            "X-Goog-FieldMask": ",".join(prefix + f for f in mask),
        }

    def text_search(self, query: str, *, mask: tuple[str, ...] = STORABLE_FIELDS,
                    max_results: int = 20) -> dict:
        """Busca por texto (ex.: 'oficinas mecânicas em Rio Verde, GO')."""
        self._guard()
        import httpx

        body = {"textQuery": query, "maxResultCount": min(max_results, 20)}
        with httpx.Client(timeout=20.0) as c:
            r = c.post(
                f"{PLACES_BASE}/places:searchText",
                headers=self._headers(mask),
                json=body,
            )
            r.raise_for_status()
            return r.json()

    def nearby_search(self, lat: float, lng: float, radius_m: float,
                      included_types: list[str] | None = None, *,
                      mask: tuple[str, ...] = STORABLE_FIELDS,
                      max_results: int = 20) -> dict:
        self._guard()
        import httpx

        body = {
            "maxResultCount": min(max_results, 20),
            "locationRestriction": {
                "circle": {"center": {"latitude": lat, "longitude": lng},
                           "radius": radius_m}
            },
        }
        if included_types:
            body["includedTypes"] = included_types
        with httpx.Client(timeout=20.0) as c:
            r = c.post(
                f"{PLACES_BASE}/places:searchNearby",
                headers=self._headers(mask),
                json=body,
            )
            r.raise_for_status()
            return r.json()

    def place_details(self, place_id: str, *,
                      mask: tuple[str, ...] = STORABLE_FIELDS) -> dict:
        self._guard()
        import httpx

        with httpx.Client(timeout=20.0) as c:
            r = c.get(
                f"{PLACES_BASE}/places/{place_id}",
                headers=self._headers(mask, prefix=""),
            )
            r.raise_for_status()
            return r.json()

    @staticmethod
    def split_result(place: dict) -> tuple[dict, dict]:
        """Separa o retorno em (armazenável, apenas_exibivel)."""
        storable = {k: v for k, v in place.items() if k in STORABLE_FIELDS}
        display = {k: v for k, v in place.items() if k in DISPLAY_ONLY_FIELDS}
        return storable, display
