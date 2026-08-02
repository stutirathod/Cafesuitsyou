import os
import json
import time
import logging
from typing import List, Dict, Any, Set
import requests
import pandas as pd
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
API_KEY = os.getenv("GOOGLE_PLACES_API_KEY")

if not API_KEY:
    raise ValueError("API Key not found. Please set GOOGLE_PLACES_API_KEY in a .env file.")

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("pipeline.log"),
        logging.StreamHandler()
    ]
)

# Constants & Paths
COMPLETED_AREAS_FILE = "completed_areas.json"
FAILED_AREAS_FILE = "failed_areas.json"
PROGRESS_DATA_FILE = "raw_cafes_progress.json"
FINAL_CSV = "cafes_ahmedabad.csv"
FINAL_JSON = "cafes_ahmedabad.json"

# Extensive list of Ahmedabad areas
AHMEDABAD_AREAS = [
    "Navrangpura", "Nikol", "Maninagar", "Satellite", "Vastrapur", "Bodakdev",
    "Thaltej", "Chandkheda", "Sabarmati", "Gota", "Bopal", "South Bopal",
    "Prahlad Nagar", "SG Highway", "Science City", "Ghatlodia", "Naranpura",
    "Memnagar", "Paldi", "Ellis Bridge", "Ambawadi", "Shahibaug", "Naroda",
    "Odhav", "Vastral", "CTM", "Isanpur", "Vatva", "Ranip", "Motera",
    "Chandlodia", "New Ranip", "Kalupur", "Raipur", "Jamalpur", "Khadia",
    "Dariyapur", "Saraspur", "Meghaninagar", "Asarwa", "Rakhial", "Gomtipur",
    "Amraiwadi", "Jodhpur", "Shyamal", "Makarba", "Shela", "Ghuma", "Lambha",
    "Narol", "Hansol", "Airport Area", "Vasna", "Usmanpura", "Girdhar Nagar",
    "Juhapura", "Sarkhej", "Vejalpur", "Dani Limda", "Kankaria", "Khokhra"
]

# Field Mask for Places API (New) - Specifies exactly what data to return (and bill for)
# FIX: places.reviews was missing from this string despite the old comment claiming
# it had been added. Google's Places API (New) only returns fields you explicitly
# request in the mask -- unrequested fields are silently omitted (no error), which
# is why the terminal debug print always showed 0 reviews for search results.
FIELD_MASK = (
    "places.id,places.displayName,places.formattedAddress,places.location,"
    "places.rating,places.userRatingCount,places.businessStatus,places.primaryType,"
    "places.types,places.priceLevel,places.nationalPhoneNumber,places.websiteUri,"
    "places.googleMapsUri,places.regularOpeningHours,places.editorialSummary,"
    "places.takeout,places.delivery,places.dineIn,places.reservable,"
    "places.outdoorSeating,places.photos,places.reviews"
)

# Field mask for the Place Details endpoint (used later for a deeper per-place fetch)
DETAILS_FIELD_MASK = "id,displayName,reviews"


class PlacesPipeline:
    def __init__(self):
        self.api_requests_count = 0
        self.start_time = None
        self.completed_areas = self._load_json_list(COMPLETED_AREAS_FILE)
        self.failed_areas = self._load_json_list(FAILED_AREAS_FILE)
        self.collected_raw_data = self._load_json_dict(PROGRESS_DATA_FILE)

    def get_place_details(self, place_id: str) -> Dict[str, Any]:
        """
        Fetch full review data for a single place via the Place Details endpoint.

        FIX: this previously had no retry/backoff, so any transient error or
        rate limit (429) caused it to silently return {} -- which then looked
        identical to "this place genuinely has no reviews" downstream. It now
        shares the same exponential backoff behavior as the search calls, and
        logs the raw status/body on failure so failures are distinguishable
        from empty results in pipeline.log.
        """
        url = f"https://places.googleapis.com/v1/places/{place_id}"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": API_KEY,
            "X-Goog-FieldMask": DETAILS_FIELD_MASK
        }

        max_retries = 5
        backoff_factor = 2

        for attempt in range(max_retries):
            try:
                self.api_requests_count += 1
                response = requests.get(url, headers=headers, timeout=15)

                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 429:
                    sleep_time = backoff_factor ** attempt
                    logging.warning(
                        f"Details API rate limited (429) for place_id={place_id}. "
                        f"Retrying in {sleep_time}s..."
                    )
                    time.sleep(sleep_time)
                else:
                    logging.error(
                        f"Details API Error {response.status_code} for place_id={place_id}: "
                        f"{response.text}"
                    )
                    break
            except requests.exceptions.RequestException as e:
                sleep_time = backoff_factor ** attempt
                logging.warning(
                    f"Details request exception for place_id={place_id}: {e}. "
                    f"Retrying in {sleep_time}s..."
                )
                time.sleep(sleep_time)

        return {}

    def _load_json_list(self, filename: str) -> List[str]:
        if os.path.exists(filename):
            with open(filename, 'r') as f:
                return json.load(f)
        return []

    def _save_json_list(self, filename: str, data: List[str]):
        with open(filename, 'w') as f:
            json.dump(data, f, indent=4)

    def _load_json_dict(self, filename: str) -> Dict[str, Any]:
        if os.path.exists(filename):
            with open(filename, 'r') as f:
                return json.load(f)
        return {}

    def _save_json_dict(self, filename: str, data: Dict[str, Any]):
        with open(filename, 'w') as f:
            json.dump(data, f, indent=4)

    def _api_request_with_backoff(self, url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
        """Handles API calls with exponential backoff for rate limits or transient errors."""
        max_retries = 5
        backoff_factor = 2

        for attempt in range(max_retries):
            try:
                self.api_requests_count += 1
                response = requests.post(url, json=payload, headers=headers, timeout=15)

                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 429:
                    sleep_time = backoff_factor ** attempt
                    logging.warning(f"Rate limited (429). Retrying in {sleep_time}s...")
                    time.sleep(sleep_time)
                else:
                    logging.error(f"API Error {response.status_code}: {response.text}")
                    break
            except requests.exceptions.RequestException as e:
                sleep_time = backoff_factor ** attempt
                logging.warning(f"Request exception: {e}. Retrying in {sleep_time}s...")
                time.sleep(sleep_time)

        return {}

    def search_places_new(self, query: str) -> List[Dict[str, Any]]:
        url = "https://places.googleapis.com/v1/places:searchText"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": API_KEY,
            "X-Goog-FieldMask": FIELD_MASK
        }

        results = []
        payload = {"textQuery": query, "languageCode": "en"}

        while True:
            data = self._api_request_with_backoff(url, headers, payload)
            if not data:
                break

            if "places" not in data:
                logging.info(f"Debug Raw Response for '{query}': {json.dumps(data)}")

            places = data.get("places", [])
            for place in places:
                # Prints the name and review count to the terminal, as requested.
                # Now that places.reviews is in FIELD_MASK, this will show real
                # counts for places that have reviews.
                name = place.get("displayName", {}).get("text", "Unknown")
                reviews = place.get("reviews", [])
                print(f"DEBUG: Found {len(reviews)} reviews for {name}")
                if reviews:
                    print(f"   Sample review: {reviews[0].get('text', {}).get('text', 'No text')}")

            results.extend(places)

            next_token = data.get("nextPageToken")
            if next_token:
                payload["pageToken"] = next_token
                time.sleep(1.5)
            else:
                break

        return results

    def run(self):
        self.start_time = time.time()
        logging.info("Starting Ahmedabad Cafe Data Collection Pipeline...")

        for area in AHMEDABAD_AREAS:
            if area in self.completed_areas:
                logging.info(f"Skipping area (already completed): {area}")
                continue

            logging.info(f"Processing area: {area}")
            area_cafes = []

            search_queries = [f"cafes in {area}, Ahmedabad", f"coffee shops in {area}, Ahmedabad"]

            area_success = True
            for query in search_queries:
                try:
                    logging.info(f"Executing search: '{query}'")
                    found_places = self.search_places_new(query)
                    area_cafes.extend(found_places)
                except Exception as e:
                    logging.error(f"Failed executing search '{query}': {e}")
                    area_success = False

            if area_success:
                self.collected_raw_data[area] = area_cafes
                self.completed_areas.append(area)
                if area in self.failed_areas:
                    self.failed_areas.remove(area)
            else:
                if area not in self.failed_areas:
                    self.failed_areas.append(area)

            self._save_json_dict(PROGRESS_DATA_FILE, self.collected_raw_data)
            self._save_json_list(COMPLETED_AREAS_FILE, self.completed_areas)
            self._save_json_list(FAILED_AREAS_FILE, self.failed_areas)

            time.sleep(1)

        self.process_and_export()

    def process_and_export(self):
        """Flattens data, cleans it, removes duplicates, and exports datasets."""
        logging.info("Beginning Data Deduplication and Export Phase...")

        all_places = []
        for area, places in self.collected_raw_data.items():
            for p in places:
                p['assigned_search_area'] = area
                all_places.append(p)

        total_fetched = len(all_places)

        unique_places_dict = {}
        duplicate_count = 0

        for place in all_places:
            place_id = place.get('id')
            if not place_id:
                continue

            if place_id in unique_places_dict:
                duplicate_count += 1
            else:
                unique_places_dict[place_id] = place

        final_unique_places = []
        seen_coordinates_names = set()

        for pid, place in unique_places_dict.items():
            name = place.get('displayName', {}).get('text', '').lower().strip()
            lat = place.get('location', {}).get('latitude')
            lng = place.get('location', {}).get('longitude')

            signature = f"{name}_{round(lat, 4) if lat else ''}_{round(lng, 4) if lng else ''}"

            if signature in seen_coordinates_names and signature != "__":
                duplicate_count += 1
            else:
                seen_coordinates_names.add(signature)
                final_unique_places.append(place)

        flattened_data = []
        for p in final_unique_places:
            photo_refs = [photo.get('name') for photo in p.get('photos', []) if 'name' in photo]

            # If Text Search already returned reviews (now that places.reviews is
            # requested), keep those and only fall back to a Details call when
            # they're missing -- this also cuts down on extra API cost/latency.
            if not p.get("reviews"):
                if p.get("id"):
                    details = self.get_place_details(p["id"])
                    review_count = len(details.get("reviews", []))
                    print(f"DEBUG: Details fetch for {p.get('displayName', {}).get('text', 'Unknown')} -> {review_count} reviews")
                    p["reviews"] = details.get("reviews", [])
                    time.sleep(0.2)
            else:
                print(f"DEBUG: Using {len(p['reviews'])} reviews already present from search for {p.get('displayName', {}).get('text', 'Unknown')}")

            row = {
                "Place ID": p.get("id"),
                "Display Name": p.get("displayName", {}).get("text"),
                "Formatted Address": p.get("formattedAddress"),
                "Source Search Area": p.get("assigned_search_area"),
                "Latitude": p.get("location", {}).get("latitude"),
                "Longitude": p.get("location", {}).get("longitude"),
                "Rating": p.get("rating"),
                "User Rating Count": p.get("userRatingCount"),
                "Business Status": p.get("businessStatus"),
                "Primary Type": p.get("primaryType"),
                "Types": ", ".join(p.get("types", [])),
                "Price Level": p.get("priceLevel"),
                "National Phone Number": p.get("nationalPhoneNumber"),
                "International Phone Number": p.get("internationalPhoneNumber"),
                "Website URI": p.get("websiteUri"),
                "Google Maps URI": p.get("googleMapsUri"),
                "Editorial Summary": p.get("editorialSummary", {}).get("text"),
                "Takeout": p.get("takeout"),
                "Delivery": p.get("delivery"),
                "Dine-in": p.get("dineIn"),
                "Reservable": p.get("reservable"),
                "Serves Breakfast": p.get("servesBreakfast"),
                "Serves Lunch": p.get("servesLunch"),
                "Serves Dinner": p.get("servesDinner"),
                "Serves Coffee": p.get("servesCoffee"),
                "Serves Dessert": p.get("servesDessert"),
                "Serves Vegetarian Food": p.get("servesVegetarianFood"),
                "Outdoor Seating": p.get("outdoorSeating"),
                "Live Music": p.get("liveMusic"),
                "Good for Children": p.get("goodForChildren"),
                "Good for Groups": p.get("goodForGroups"),
                "Pure Service Area Business": p.get("pureServiceAreaBusiness"),
                "UTC Offset Minutes": p.get("utcOffsetMinutes"),
                "Photo References": ", ".join(photo_refs),
                "Reviews": json.dumps(p.get("reviews", [])),
                "Current Opening Hours": json.dumps(p.get("currentOpeningHours")),
                "Regular Opening Hours": json.dumps(p.get("regularOpeningHours")),
                "Payment Options": json.dumps(p.get("paymentOptions")),
                "Parking Options": json.dumps(p.get("parkingOptions")),
                "Accessibility Options": json.dumps(p.get("accessibilityOptions"))
            }
            flattened_data.append(row)

        df = pd.DataFrame(flattened_data)
        df.to_csv(FINAL_CSV, index=False, encoding='utf-8-sig')

        with open(FINAL_JSON, 'w', encoding='utf-8') as f:
            json.dump(final_unique_places, f, ensure_ascii=False, indent=4)

        elapsed_time = time.time() - self.start_time
        print("\n" + "=" * 40 + "\nPIPELINE EXECUTION FINAL REPORT\n" + "=" * 40)
        print(f"Total Areas Searched:     {len(self.completed_areas)} / {len(AHMEDABAD_AREAS)}")
        print(f"Failed Areas:             {len(self.failed_areas)}")
        print(f"Total Raw Cafes Fetched:  {total_fetched}")
        print(f"Duplicate Cafes Removed:  {duplicate_count}")
        print(f"Final Unique Cafes Saved: {len(final_unique_places)}")
        print(f"Total API Requests Made:  {self.api_requests_count}")
        print(f"Total Execution Time:     {elapsed_time:.2f} seconds ({elapsed_time/60:.2f} minutes)")
        print("=" * 40)


if __name__ == "__main__":
    pipeline = PlacesPipeline()
    pipeline.run()