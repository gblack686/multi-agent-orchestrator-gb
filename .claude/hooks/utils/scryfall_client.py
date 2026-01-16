#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.8"
# dependencies = [
#     "requests",
# ]
# ///

"""
ScryFall API Client for Magic: The Gathering card data.

This module provides a client for fetching MTG card data from the Scryfall API
with local JSON caching support. Cards are mapped to categories based on their
color identity, providing thematic card suggestions for various system categories.

Usage:
    from scryfall_client import ScryfallClient
    from pathlib import Path

    client = ScryfallClient(cache_path=Path("./cache"))
    card = client.get_card_for_category("logging")
    print(card["name"], card["color_meaning"])
"""

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests


# Category to MTG color mapping with thematic meanings
CATEGORY_COLOR_MAP: Dict[str, Tuple[str, str]] = {
    "logging": ("blue", "Knowledge & Information"),
    "security": ("black", "Forbidden Knowledge"),
    "automation": ("red", "Action & Chaos"),
    "integration": ("green", "Growth & Connection"),
    "analysis": ("blue", "Analysis & Logic"),
    "generation": ("white", "Creation & Order"),
    "testing": ("green", "Growth & Testing"),
    "monitoring": ("blue", "Observation"),
    "validation": ("white", "Vigilance & Standards"),
    "notification": ("red", "Urgency & Alerts"),
    "context": ("black", "Complexity & Knowledge"),
    "lifecycle": ("green", "Growth & Cycle"),
    "input": ("colorless", "No Allegiance"),
}

# Default fallback cards when API is unavailable
DEFAULT_CARDS: Dict[str, Dict[str, str]] = {
    "blue": {
        "name": "Thought Vessel",
        "color": "blue",
        "color_meaning": "Knowledge & Information",
        "artist": "Livia Prima",
        "art_url": "",
        "scryfall_url": "https://scryfall.com/card/cmr/346/thought-vessel",
        "mana_cost": "{2}",
        "type_line": "Artifact",
    },
    "black": {
        "name": "Dark Confidant",
        "color": "black",
        "color_meaning": "Forbidden Knowledge",
        "artist": "Scott M. Fischer",
        "art_url": "",
        "scryfall_url": "https://scryfall.com/card/2xm/81/dark-confidant",
        "mana_cost": "{1}{B}",
        "type_line": "Creature - Human Wizard",
    },
    "red": {
        "name": "Lightning Bolt",
        "color": "red",
        "color_meaning": "Action & Chaos",
        "artist": "Christopher Moeller",
        "art_url": "",
        "scryfall_url": "https://scryfall.com/card/2xm/117/lightning-bolt",
        "mana_cost": "{R}",
        "type_line": "Instant",
    },
    "green": {
        "name": "Llanowar Elves",
        "color": "green",
        "color_meaning": "Growth & Connection",
        "artist": "Anson Maddocks",
        "art_url": "",
        "scryfall_url": "https://scryfall.com/card/m19/314/llanowar-elves",
        "mana_cost": "{G}",
        "type_line": "Creature - Elf Druid",
    },
    "white": {
        "name": "Serra Angel",
        "color": "white",
        "color_meaning": "Creation & Order",
        "artist": "Douglas Shuler",
        "art_url": "",
        "scryfall_url": "https://scryfall.com/card/dmr/31/serra-angel",
        "mana_cost": "{3}{W}{W}",
        "type_line": "Creature - Angel",
    },
    "colorless": {
        "name": "Ornithopter",
        "color": "colorless",
        "color_meaning": "No Allegiance",
        "artist": "Amy Weber",
        "art_url": "",
        "scryfall_url": "https://scryfall.com/card/aer/167/ornithopter",
        "mana_cost": "{0}",
        "type_line": "Artifact Creature - Thopter",
    },
}

# Color code to Scryfall query parameter
COLOR_QUERY_MAP: Dict[str, str] = {
    "white": "w",
    "blue": "u",
    "black": "b",
    "red": "r",
    "green": "g",
    "colorless": "c",
}

# Cache TTL in hours
CACHE_TTL_HOURS = 24

# Rate limit delay in seconds
RATE_LIMIT_DELAY = 1.0

# Scryfall API base URL
SCRYFALL_API_BASE = "https://api.scryfall.com"


class ScryfallClient:
    """
    Client for fetching Magic: The Gathering card data from Scryfall API.

    This client provides category-based card lookups with local JSON caching.
    Cards are mapped to categories based on their color identity, providing
    thematic associations between system concepts and MTG colors.

    Attributes:
        cache_path: Path to the directory where cache files are stored.
        cache_file: Path to the JSON cache file.
        cache: In-memory cache dictionary.
        last_request_time: Timestamp of the last API request for rate limiting.

    Example:
        >>> client = ScryfallClient(Path("./cache"))
        >>> card = client.get_card_for_category("logging")
        >>> print(f"{card['name']} - {card['color_meaning']}")
        Thought Vessel - Knowledge & Information
    """

    def __init__(self, cache_path: Path) -> None:
        """
        Initialize the Scryfall client with a cache directory.

        Args:
            cache_path: Path to the directory where the cache file will be stored.
                       The directory will be created if it doesn't exist.
        """
        self.cache_path = cache_path
        self.cache_file = cache_path / "mtg-cards.json"
        self.cache: Dict[str, Any] = {}
        self.last_request_time: float = 0.0

        # Ensure cache directory exists
        self.cache_path.mkdir(parents=True, exist_ok=True)

        # Load existing cache
        self._load_cache()

    def _load_cache(self) -> None:
        """
        Load the cache from the JSON file.

        If the cache file doesn't exist or is corrupted, initializes an empty cache.
        The cache structure is:
        {
            "timestamp": ISO datetime string,
            "cards": {
                "category_key": card_dict,
                ...
            }
        }
        """
        if not self.cache_file.exists():
            self.cache = {"timestamp": None, "cards": {}}
            return

        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                self.cache = json.load(f)

            # Validate cache structure
            if "cards" not in self.cache:
                self.cache = {"timestamp": None, "cards": {}}

        except (json.JSONDecodeError, IOError) as e:
            # Corrupted or unreadable cache, start fresh
            self.cache = {"timestamp": None, "cards": {}}

    def _save_cache(self) -> None:
        """
        Save the current cache to the JSON file.

        Updates the timestamp before saving. Handles IO errors gracefully.
        """
        self.cache["timestamp"] = datetime.utcnow().isoformat()

        try:
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, indent=2, ensure_ascii=False)
        except IOError:
            # Failed to save cache, continue without persisting
            pass

    def _is_cache_valid(self) -> bool:
        """
        Check if the cache is still valid based on TTL.

        Returns:
            True if the cache exists and is within the TTL period, False otherwise.
        """
        timestamp_str = self.cache.get("timestamp")
        if not timestamp_str:
            return False

        try:
            cache_time = datetime.fromisoformat(timestamp_str)
            expiry_time = cache_time + timedelta(hours=CACHE_TTL_HOURS)
            return datetime.utcnow() < expiry_time
        except (ValueError, TypeError):
            return False

    def _get_color_for_category(self, category: str) -> Tuple[str, str]:
        """
        Get the MTG color and thematic meaning for a category.

        Args:
            category: The category name (e.g., "logging", "security").

        Returns:
            Tuple of (color, color_meaning). Defaults to ("colorless", "No Allegiance")
            if the category is not found in the mapping.
        """
        category_lower = category.lower().strip()
        return CATEGORY_COLOR_MAP.get(category_lower, ("colorless", "No Allegiance"))

    def _rate_limit(self) -> None:
        """
        Enforce rate limiting between API requests.

        Scryfall requests a minimum of 50-100ms between requests. We use 1 second
        to be a good API citizen and avoid any rate limiting issues.
        """
        current_time = time.time()
        elapsed = current_time - self.last_request_time

        if elapsed < RATE_LIMIT_DELAY:
            time.sleep(RATE_LIMIT_DELAY - elapsed)

        self.last_request_time = time.time()

    def _make_api_request(self, endpoint: str, params: Optional[Dict[str, str]] = None) -> Optional[Dict[str, Any]]:
        """
        Make a rate-limited request to the Scryfall API.

        Args:
            endpoint: The API endpoint (e.g., "/cards/search").
            params: Optional query parameters.

        Returns:
            The JSON response as a dictionary, or None if the request failed.
        """
        self._rate_limit()

        url = f"{SCRYFALL_API_BASE}{endpoint}"
        headers = {
            "Accept": "application/json",
            "User-Agent": "ClaudeHooks-ScryfallClient/1.0",
        }

        try:
            response = requests.get(url, params=params, headers=headers, timeout=10)

            if response.status_code == 404:
                # No results found, not an error
                return None

            response.raise_for_status()
            return response.json()

        except requests.exceptions.RequestException:
            # Network error, timeout, or other request failure
            return None
        except json.JSONDecodeError:
            # Invalid JSON response
            return None

    def search_cards(self, query: str, color: str) -> List[Dict[str, Any]]:
        """
        Search for cards using Scryfall's search API.

        Args:
            query: The search query (e.g., "type:enchantment").
            color: The MTG color to filter by (e.g., "blue", "red").

        Returns:
            List of card dictionaries from the API, or empty list if the search failed.

        Example:
            >>> cards = client.search_cards("type:instant", "red")
            >>> print(len(cards))
            175
        """
        color_code = COLOR_QUERY_MAP.get(color.lower(), "c")

        # Build the full query with color filter
        if color_code == "c":
            full_query = f"{query} color:colorless"
        else:
            full_query = f"{query} color:{color_code}"

        params = {
            "q": full_query,
            "order": "edhrec",  # Sort by popularity
            "unique": "cards",
        }

        result = self._make_api_request("/cards/search", params)

        if result and "data" in result:
            return result["data"]

        return []

    def _parse_card_data(self, card_data: Dict[str, Any], color: str, color_meaning: str) -> Dict[str, str]:
        """
        Parse raw Scryfall card data into our standardized format.

        Args:
            card_data: Raw card data from Scryfall API.
            color: The MTG color name.
            color_meaning: The thematic meaning of the color.

        Returns:
            Standardized card dictionary with required fields.
        """
        # Handle image URIs - prefer art_crop, fall back to normal
        image_uris = card_data.get("image_uris", {})
        art_url = image_uris.get("art_crop", "")

        # Some cards (like double-faced) have images in card_faces
        if not art_url and "card_faces" in card_data:
            faces = card_data.get("card_faces", [])
            if faces and "image_uris" in faces[0]:
                art_url = faces[0]["image_uris"].get("art_crop", "")

        return {
            "name": card_data.get("name", "Unknown Card"),
            "color": color,
            "color_meaning": color_meaning,
            "artist": card_data.get("artist", "Unknown Artist"),
            "art_url": art_url,
            "scryfall_url": card_data.get("scryfall_uri", ""),
            "mana_cost": card_data.get("mana_cost", ""),
            "type_line": card_data.get("type_line", ""),
        }

    def _get_default_card(self, color: str, color_meaning: str) -> Dict[str, str]:
        """
        Get a default fallback card for a color.

        Args:
            color: The MTG color name.
            color_meaning: The thematic meaning to use.

        Returns:
            Default card dictionary for the specified color.
        """
        default = DEFAULT_CARDS.get(color, DEFAULT_CARDS["colorless"]).copy()
        default["color_meaning"] = color_meaning
        return default

    def get_card_for_category(self, category: str) -> Dict[str, str]:
        """
        Get a Magic: The Gathering card for a given category.

        This method maps system categories to MTG colors and returns a thematically
        appropriate card. Results are cached locally to minimize API calls.

        Args:
            category: The category name (e.g., "logging", "security", "automation").

        Returns:
            Dictionary containing card information:
            - name: Card name
            - color: MTG color (white, blue, black, red, green, colorless)
            - color_meaning: Thematic meaning of the color for this category
            - artist: Card artist name
            - art_url: URL to the card's art crop image
            - scryfall_url: URL to the card's Scryfall page
            - mana_cost: Card's mana cost
            - type_line: Card's type line

        Example:
            >>> card = client.get_card_for_category("logging")
            >>> print(f"Card: {card['name']}")
            >>> print(f"Color: {card['color']} ({card['color_meaning']})")
            Card: Thought Vessel
            Color: blue (Knowledge & Information)
        """
        color, color_meaning = self._get_color_for_category(category)
        cache_key = f"{category.lower()}_{color}"

        # Check if we have a cached card that's still valid
        if self._is_cache_valid() and cache_key in self.cache.get("cards", {}):
            cached_card = self.cache["cards"][cache_key].copy()
            # Ensure color_meaning is current (in case mapping changed)
            cached_card["color_meaning"] = color_meaning
            return cached_card

        # Search for appropriate cards based on color
        # We look for various card types that fit the theme
        search_queries = [
            "type:enchantment",
            "type:artifact",
            "type:instant",
            "type:sorcery",
        ]

        # Try different card types to find a good thematic match
        for query in search_queries:
            cards = self.search_cards(query, color)

            if cards:
                # Take the first (most popular) card
                card_data = cards[0]
                parsed_card = self._parse_card_data(card_data, color, color_meaning)

                # Cache the result
                if "cards" not in self.cache:
                    self.cache["cards"] = {}
                self.cache["cards"][cache_key] = parsed_card
                self._save_cache()

                return parsed_card

        # Fallback to default card if API fails
        return self._get_default_card(color, color_meaning)

    def get_random_card_for_category(self, category: str) -> Dict[str, str]:
        """
        Get a random Magic: The Gathering card for a given category.

        Similar to get_card_for_category but uses Scryfall's random endpoint
        for variety. Does not use caching.

        Args:
            category: The category name.

        Returns:
            Dictionary containing card information (same format as get_card_for_category).
        """
        color, color_meaning = self._get_color_for_category(category)
        color_code = COLOR_QUERY_MAP.get(color.lower(), "c")

        # Build query for random card of this color
        if color_code == "c":
            query = "color:colorless"
        else:
            query = f"color:{color_code}"

        params = {"q": query}
        result = self._make_api_request("/cards/random", params)

        if result:
            return self._parse_card_data(result, color, color_meaning)

        return self._get_default_card(color, color_meaning)

    def clear_cache(self) -> None:
        """
        Clear all cached card data.

        This removes both the in-memory cache and the cache file on disk.
        """
        self.cache = {"timestamp": None, "cards": {}}

        try:
            if self.cache_file.exists():
                self.cache_file.unlink()
        except IOError:
            pass

    def get_all_categories(self) -> List[str]:
        """
        Get a list of all supported categories.

        Returns:
            List of category names that can be used with get_card_for_category.
        """
        return list(CATEGORY_COLOR_MAP.keys())

    def get_color_meanings(self) -> Dict[str, str]:
        """
        Get a mapping of all colors to their thematic meanings.

        Returns:
            Dictionary mapping color names to their meanings.
        """
        meanings: Dict[str, str] = {}
        for color, meaning in CATEGORY_COLOR_MAP.values():
            if color not in meanings:
                meanings[color] = meaning
        return meanings


def main() -> None:
    """
    Command line interface for testing the Scryfall client.

    Usage:
        python scryfall_client.py [category]

    If no category is provided, tests all categories.
    """
    import sys

    # Use a temporary cache directory for testing
    cache_path = Path.cwd() / ".cache" / "scryfall"
    client = ScryfallClient(cache_path)

    if len(sys.argv) > 1:
        # Test specific category
        category = sys.argv[1]
        print(f"\nFetching card for category: {category}")
        card = client.get_card_for_category(category)
        _print_card(card)
    else:
        # Test all categories
        print("Testing Scryfall Client")
        print("=" * 50)
        print("\nSupported categories:")
        for cat in client.get_all_categories():
            print(f"  - {cat}")

        print("\nFetching cards for each category...")
        print("-" * 50)

        for category in client.get_all_categories():
            print(f"\nCategory: {category}")
            card = client.get_card_for_category(category)
            _print_card(card)


def _print_card(card: Dict[str, str]) -> None:
    """
    Pretty print a card dictionary.

    Args:
        card: Card dictionary to print.
    """
    print(f"  Name: {card['name']}")
    print(f"  Color: {card['color']} ({card['color_meaning']})")
    print(f"  Type: {card['type_line']}")
    print(f"  Mana Cost: {card['mana_cost']}")
    print(f"  Artist: {card['artist']}")
    if card['art_url']:
        print(f"  Art URL: {card['art_url'][:60]}...")
    if card['scryfall_url']:
        print(f"  Scryfall: {card['scryfall_url']}")


if __name__ == "__main__":
    main()
