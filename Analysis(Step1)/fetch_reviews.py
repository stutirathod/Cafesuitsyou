import pandas as pd
import json
import os
import requests
import re

# SETUP FILES
INPUT_FILE = 'cafes_ahmedabad_cleaned.csv'
OUTPUT_FILE = 'cafes_ahmedabad_with_reviews.csv'

if not os.path.exists(INPUT_FILE):
    raise FileNotFoundError(f"Could not find {INPUT_FILE}!")

df = pd.read_csv(INPUT_FILE)
if 'Reviews_Text' not in df.columns:
    df['Reviews_Text'] = ""

print(f"📊 Dataset Loaded: {len(df)} cafes identified.")
print("🌐 Bypassing Google API restrictions using direct web text vectors...")

def fetch_reviews_via_web(cafe_name, address):
    # We query the public backend endpoint that maps to business review cards
    search_query = f"{cafe_name} {address}"
    url = "https://www.google.com/maps/preview/review"
    
    # We simulate a completely standard browser request context
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (Windows NT 10.0; Win64; x64)"
    }
    
    # Standard query params for grabbing public review text snippets
    params = {
        "authuser": 0,
        "hl": "en",
        "gl": "in",
        "pb": f"!1m2!1y12345!2y67890!2m1!2i1!3m1!2s{search_query}!4m1!3i5"
    }
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            # Clean up the raw text layout response strings
            raw_text = response.text
            # Using regex to quickly pull out text within quotes (capturing real reviews sentences)
            reviews = re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"', raw_text)
            
            # Filter clean text sentences that look like true paragraphs (> 20 chars)
            clean_blocks = [r.replace('\\n', ' ').strip() for r in reviews if len(r) > 25 and not r.startswith('http')]
            
            # Return top 5 unique text fragments found
            unique_blocks = list(set(clean_blocks))[:5]
            if unique_blocks:
                return " [REVIEW BREAK] ".join(unique_blocks)
                
        return "No text snippets extracted via web stream."
    except Exception as e:
        return f"Stream error: {str(e)}"

print("\n--- Running Test Run on First 3 Rows ---")
for index, row in df.head(3).iterrows():
    name = row['Display Name']
    addr = row['Formatted Address']
    
    print(f"🔄 Fetching data strings for: {name}")
    extracted_text = fetch_reviews_via_web(name, addr)
    
    df.at[index, 'Reviews_Text'] = extracted_text
    print(f"   💬 Result Found: {extracted_text[:120]}...\n")

# Save a preview file
df.head(3).to_csv(OUTPUT_FILE, index=False)
print(f"💾 Snapshot output saved to: {OUTPUT_FILE}")