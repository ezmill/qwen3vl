"""Google Lens reverse image search client for artist/title identification."""

import time
import concurrent.futures
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

import ollama

from .logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class ImageSearchResult:
    """Parsed result from reverse image search."""
    artist: Optional[str] = None
    title: Optional[str] = None
    source_url: Optional[str] = None
    raw_title: Optional[str] = None  # Original result title for debugging


def _run_playwright_search(file_path: str) -> Optional[dict]:
    """Run Playwright search in a separate thread to avoid asyncio conflicts."""
    from playwright.sync_api import sync_playwright
    import re as regex

    playwright = sync_playwright().start()
    browser = playwright.chromium.launch(headless=True, slow_mo=50)

    context = browser.new_context(
        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        viewport={'width': 1280, 'height': 720}
    )
    page = context.new_page()

    try:
        # Go to Yandex Images
        page.goto("https://yandex.com/images/")
        page.wait_for_load_state("networkidle")
        time.sleep(1)

        # Click the camera icon to open reverse image search
        camera_button = page.locator('[data-bem*="cbir"]').first
        if camera_button.count() == 0:
            camera_button = page.locator('button.input__cbir-button').first
        if camera_button.count() == 0:
            camera_button = page.locator('[class*="cbir"]').first

        camera_button.click()
        time.sleep(1)

        # Upload file
        file_input = page.locator('input[type="file"]').first
        file_input.set_input_files(file_path)

        # Wait for results
        page.wait_for_load_state("networkidle")
        time.sleep(3)

        results = {"match": None, "similar": []}

        # Get page titles from results
        items = page.locator('.CbirSites-Item').all()
        for item in items[:10]:
            try:
                full_text = item.text_content() or ""
                clean_text = regex.sub(r'^\d+[×x]\d+', '', full_text).strip()
                link_elem = item.locator('a').first
                url = link_elem.get_attribute("href") if link_elem.count() > 0 else ""

                if clean_text and len(clean_text) > 5:
                    results["similar"].append({
                        "title": clean_text,
                        "pageURL": url or "",
                        "sourceWebsite": ""
                    })
            except Exception:
                continue

        # Check for text recognition results
        text_items = page.locator('.CbirObjectResponse-Title, [class*="Object"]').all()
        for item in text_items[:5]:
            try:
                title = item.text_content()
                if title and len(title) > 3 and not results["match"]:
                    results["match"] = {"title": title.strip(), "pageURL": ""}
            except Exception:
                continue

        return results if results["match"] or results["similar"] else None

    except Exception as e:
        logger.error(f"Yandex search error: {e}")
        return None
    finally:
        context.close()
        browser.close()
        playwright.stop()


class YandexImageSearch:
    """Yandex reverse image search - less aggressive bot detection than Google."""

    def __init__(self):
        pass

    def close(self):
        """No-op for compatibility."""
        pass

    def search_by_file(self, file_path: str) -> Optional[dict]:
        """Search Yandex Images by file. Runs in a thread to avoid asyncio conflicts."""
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(_run_playwright_search, file_path)
            return future.result(timeout=60)


# Alias for backwards compatibility
GoogleLensClient = YandexImageSearch


class GoogleImageSearch:
    """Client for Google Lens reverse image search."""

    def __init__(self, delay: float = 2.5):
        """Initialize the search client.

        Args:
            delay: Minimum seconds between requests to avoid rate limiting
        """
        self.delay = delay
        self._last_request = 0.0
        self._lens = GoogleLensClient()

    def search(self, image_path: Path) -> Optional[ImageSearchResult]:
        """Search Google Lens for image and extract artist/title.

        Args:
            image_path: Path to the image file

        Returns:
            ImageSearchResult if artist/title found, None otherwise
        """
        # Rate limiting
        elapsed = time.time() - self._last_request
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)

        try:
            results = self._lens.search_by_file(str(image_path))
            self._last_request = time.time()

            if not results:
                return None

            # Parse results for artist/title patterns
            return self._parse_results(results)
        except Exception as e:
            # Log but don't raise - caller handles missing results
            logger.error(f"Search error: {e}")
            return None

    def _parse_results(self, results: dict) -> Optional[ImageSearchResult]:
        """Extract artist and title from search results using LLM.

        Results structure:
        {
            "match": {"title": str, "thumbnail": str, "pageURL": str} or None,
            "similar": [{"title": str, "sourceWebsite": str, "pageURL": str, ...}, ...]
        }
        """
        # Collect all titles from results
        titles = []
        urls = []

        if results.get("match"):
            match = results["match"]
            title = match.get("title", "")
            url = match.get("pageURL", "")
            if title and not self._is_irrelevant(title, url):
                titles.append(title)
                urls.append(url)

        for item in results.get("similar", [])[:10]:
            title = item.get("title", "") or ""
            url = item.get("pageURL", "") or ""
            if title and not self._is_irrelevant(title, url):
                titles.append(title)
                urls.append(url)

        if not titles:
            return None

        # Use LLM to extract artist/title from the collected results
        return self._extract_with_llm(titles, urls[0] if urls else "")

    def _extract_with_llm(self, titles: list[str], source_url: str) -> Optional[ImageSearchResult]:
        """Use a small LLM to extract artist name and artwork title from search results."""
        # Format the search results for the LLM
        results_text = "\n".join(f"- {t}" for t in titles[:5])

        prompt = f"""Extract the artist name and artwork title from these reverse image search results.
The results may contain messy text with concatenated URLs/domains - ignore those parts.

Search results:
{results_text}

Respond with ONLY two lines:
artist: <name or UNKNOWN>
title: <title or UNKNOWN>

If you cannot confidently identify the artist or title, respond with UNKNOWN for that field.
Do not include website names, URLs, or domain names in your answer."""

        try:
            response = ollama.chat(
                model="llama3.1:8b",  # Fast model for extraction
                messages=[{"role": "user", "content": prompt}],
                options={"temperature": 0}
            )

            content = response["message"]["content"].strip()

            # Parse response
            artist = None
            title = None

            for line in content.split("\n"):
                line = line.strip()
                if line.lower().startswith("artist:"):
                    value = line[7:].strip()
                    if value.lower() != "unknown" and value:
                        artist = value
                elif line.lower().startswith("title:"):
                    value = line[6:].strip()
                    if value.lower() != "unknown" and value:
                        title = value

            if artist or title:
                return ImageSearchResult(
                    artist=artist,
                    title=title,
                    source_url=source_url,
                    raw_title=titles[0] if titles else None
                )

        except Exception as e:
            logger.error(f"LLM extraction error: {e}")

        return None

    def _is_irrelevant(self, title: str, link: str) -> bool:
        """Check if result is likely irrelevant."""
        title_lower = title.lower()
        link_lower = link.lower()

        # Skip shopping/stock sites
        irrelevant_domains = [
            'amazon.', 'ebay.', 'etsy.', 'alibaba.',
            'shutterstock.', 'gettyimages.', 'istockphoto.',
            'pinterest.', 'facebook.', 'instagram.',
            'reddit.', 'twitter.', 'x.com'
        ]
        for domain in irrelevant_domains:
            if domain in link_lower:
                return True

        # Skip generic titles
        irrelevant_phrases = [
            'stock photo', 'stock image', 'free download',
            'wallpaper', 'similar images', 'image search',
            'buy now', 'add to cart', 'shop now'
        ]
        for phrase in irrelevant_phrases:
            if phrase in title_lower:
                return True

        return False


def get_google_search_client(delay: float = 2.5) -> GoogleImageSearch:
    """Get a Google image search client instance."""
    return GoogleImageSearch(delay=delay)
