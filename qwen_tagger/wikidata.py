"""Wikidata API client for artist enrichment."""

import httpx
from typing import Optional
from pydantic import BaseModel


class ArtistInfo(BaseModel):
    """Information about an artist from Wikidata."""
    qid: str  # Wikidata Q identifier
    name: str
    description: Optional[str] = None
    birth_year: Optional[int] = None
    death_year: Optional[int] = None
    nationality: Optional[str] = None
    movements: list[str] = []
    occupations: list[str] = []

    def to_tags(self) -> list[str]:
        """Convert artist info to structured tags."""
        tags = []

        # Nationality
        if self.nationality:
            tags.append(f"nationality:{self.nationality.lower()}")

        # Active period
        if self.birth_year and self.death_year:
            tags.append(f"active:{self.birth_year}-{self.death_year}")
        elif self.birth_year:
            tags.append(f"born:{self.birth_year}")

        # Century tag
        if self.birth_year:
            century = (self.birth_year // 100) + 1
            tags.append(f"period:{century}th century")

        # Movements
        for movement in self.movements:
            tags.append(f"movement:{movement.lower()}")

        return tags


class WikidataClient:
    """Client for querying Wikidata SPARQL endpoint."""

    SPARQL_ENDPOINT = "https://query.wikidata.org/sparql"

    # SPARQL query to find artist by name and get their info
    ARTIST_QUERY = """
    SELECT ?person ?personLabel ?personDescription ?birthYear ?deathYear
           ?nationalityLabel (GROUP_CONCAT(DISTINCT ?movementLabel; SEPARATOR="|") AS ?movements)
           (GROUP_CONCAT(DISTINCT ?occupationLabel; SEPARATOR="|") AS ?occupations)
    WHERE {{
      # Search for person by label
      ?person rdfs:label "{name}"@en .

      # Must be human
      ?person wdt:P31 wd:Q5 .

      # Occupation should be artist-related
      ?person wdt:P106 ?occupation .
      ?occupation wdt:P279* wd:Q483501 .  # subclass of artist

      # Optional: birth/death dates
      OPTIONAL {{ ?person wdt:P569 ?birthDate . BIND(YEAR(?birthDate) AS ?birthYear) }}
      OPTIONAL {{ ?person wdt:P570 ?deathDate . BIND(YEAR(?deathDate) AS ?deathYear) }}

      # Optional: nationality/citizenship
      OPTIONAL {{ ?person wdt:P27 ?nationality . }}

      # Optional: art movements
      OPTIONAL {{
        ?person wdt:P135 ?movement .
        ?movement rdfs:label ?movementLabel . FILTER(LANG(?movementLabel) = "en")
      }}

      # Occupation labels
      ?occupation rdfs:label ?occupationLabel . FILTER(LANG(?occupationLabel) = "en")

      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    GROUP BY ?person ?personLabel ?personDescription ?birthYear ?deathYear ?nationalityLabel
    LIMIT 1
    """

    # Simpler fallback query
    SIMPLE_ARTIST_QUERY = """
    SELECT ?person ?personLabel ?personDescription ?birthYear ?deathYear ?nationalityLabel
    WHERE {{
      ?person rdfs:label "{name}"@en .
      ?person wdt:P31 wd:Q5 .

      # Has some art-related occupation
      {{ ?person wdt:P106 wd:Q1028181 . }}  # painter
      UNION {{ ?person wdt:P106 wd:Q15296811 . }}  # illustrator
      UNION {{ ?person wdt:P106 wd:Q1281618 . }}  # sculptor
      UNION {{ ?person wdt:P106 wd:Q483501 . }}  # artist

      OPTIONAL {{ ?person wdt:P569 ?birthDate . BIND(YEAR(?birthDate) AS ?birthYear) }}
      OPTIONAL {{ ?person wdt:P570 ?deathDate . BIND(YEAR(?deathDate) AS ?deathYear) }}
      OPTIONAL {{ ?person wdt:P27 ?nationality . }}

      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    LIMIT 1
    """

    # Query to get movements for a known artist QID
    MOVEMENTS_QUERY = """
    SELECT (GROUP_CONCAT(DISTINCT ?movementLabel; SEPARATOR="|") AS ?movements)
    WHERE {{
      wd:{qid} wdt:P135 ?movement .
      ?movement rdfs:label ?movementLabel . FILTER(LANG(?movementLabel) = "en")
    }}
    """

    def __init__(self):
        self._client = httpx.AsyncClient(
            headers={"User-Agent": "qwen-tagger/1.0 (art reference tagging tool)"}
        )

    async def search_artist(self, name: str) -> Optional[ArtistInfo]:
        """Search for an artist by name.

        Args:
            name: Artist name to search for

        Returns:
            ArtistInfo if found, None otherwise
        """
        # Normalize name - title case
        normalized_name = name.strip().title()

        # Try simple query first (more reliable)
        try:
            result = await self._run_query(
                self.SIMPLE_ARTIST_QUERY.format(name=normalized_name)
            )

            if result and result.get("results", {}).get("bindings"):
                binding = result["results"]["bindings"][0]

                qid = binding["person"]["value"].split("/")[-1]

                # Get movements separately
                movements = await self._get_movements(qid)

                return ArtistInfo(
                    qid=qid,
                    name=binding.get("personLabel", {}).get("value", normalized_name),
                    description=binding.get("personDescription", {}).get("value"),
                    birth_year=self._parse_int(binding.get("birthYear", {}).get("value")),
                    death_year=self._parse_int(binding.get("deathYear", {}).get("value")),
                    nationality=binding.get("nationalityLabel", {}).get("value"),
                    movements=movements
                )
        except Exception:
            pass

        return None

    async def _get_movements(self, qid: str) -> list[str]:
        """Get art movements for an artist by QID."""
        try:
            result = await self._run_query(self.MOVEMENTS_QUERY.format(qid=qid))
            if result and result.get("results", {}).get("bindings"):
                movements_str = result["results"]["bindings"][0].get("movements", {}).get("value", "")
                if movements_str:
                    return [m.strip() for m in movements_str.split("|") if m.strip()]
        except Exception:
            pass
        return []

    async def _run_query(self, query: str) -> Optional[dict]:
        """Run a SPARQL query against Wikidata."""
        try:
            response = await self._client.get(
                self.SPARQL_ENDPOINT,
                params={"query": query, "format": "json"},
                timeout=10.0
            )
            response.raise_for_status()
            return response.json()
        except Exception:
            return None

    def _parse_int(self, value: Optional[str]) -> Optional[int]:
        """Parse an integer value, returning None if invalid."""
        if value is None:
            return None
        try:
            return int(value)
        except (ValueError, TypeError):
            return None

    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()


async def get_wikidata_client() -> WikidataClient:
    """Get a Wikidata client instance."""
    return WikidataClient()
