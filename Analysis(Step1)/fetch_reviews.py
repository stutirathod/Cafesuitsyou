import pandas as pd
from urllib.parse import quote_plus
from playwright.sync_api import sync_playwright

# 1. Load your full dataset
INPUT_FILE = "cafe_names.csv"
OUTPUT_FILE = "all_cafe_reviews.csv"

df = pd.read_csv(INPUT_FILE)

# REMOVED [:5] -> NOW LOADS ALL CAFES IN YOUR FILE!
cafe_list = df["Display Name"].dropna().tolist() 

results = []

print(f"🚀 Starting full run for {len(cafe_list)} cafes...")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()

    for idx, cafe in enumerate(cafe_list, 1):
        clean_name = str(cafe).split("|")[0].strip()
        search_term = f"{clean_name} Ahmedabad"
        
        print(f"\n[{idx}/{len(cafe_list)}] Processing: {search_term}")
        
        url = f"https://www.google.com/maps/search/{quote_plus(search_term)}"
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(2500)

            # Step A: Click first place if list view opens
            first_card = page.locator("a[href*='/maps/place/']").first
            if first_card.count() > 0:
                first_card.click()
                page.wait_for_timeout(2500)

            # Step B: Click "Reviews" Tab
            reviews_tab = page.locator("button[role='tab']:has-text('Reviews'), button:has-text('Reviews')").first
            if reviews_tab.count() > 0:
                reviews_tab.click()
                page.wait_for_timeout(2000)

            # Step C: Scroll down to trigger loading
            review_panel = page.locator("div.m6QEbc[role='region'], div[role='main']").first
            if review_panel.count() > 0:
                review_panel.evaluate("node => node.scrollTop = node.scrollHeight")
                page.wait_for_timeout(1500)

            # Step D: Extract cards safely using data attributes
            review_cards = page.locator("div[data-review-id]").all()
            if not review_cards:
                review_cards = page.locator("div.jftiS").all()

            if not review_cards:
                print(f"⚠️ No reviews found for '{clean_name}'")
                results.append({
                    "Cafe Name": cafe,
                    "Review Text": "No reviews found for this cafe / website unavailable"
                })
                continue

            extracted_count = 0
            seen_texts = set()  # 👈 DEDUPLICATION FIX: Tracks unique text to prevent duplicates!

            for card in review_cards:
                # Click 'More' on truncated text
                more_button = card.locator("button:has-text('More')")
                if more_button.count() > 0:
                    try:
                        more_button.first.click(timeout=800)
                        page.wait_for_timeout(200)
                    except Exception:
                        pass

                full_card_text = card.inner_text().strip()
                lines = [line.strip() for line in full_card_text.split("\n") if len(line.strip()) > 15]
                
                review_body = "No written review text provided (Rating only)"
                for line in lines:
                    if not any(skip_word in line for skip_word in ["Local Guide", "reviews", "ago", "Response from"]):
                        review_body = line
                        break

                # ONLY ADD IF NOT SEEN BEFORE
                if review_body not in seen_texts:
                    seen_texts.add(review_body)
                    results.append({
                        "Cafe Name": cafe,
                        "Review Text": review_body
                    })
                    extracted_count += 1
                    
                if extracted_count >= 5:  # Pull up to 5 unique reviews per cafe
                    break

            print(f" Saved {extracted_count} unique review(s).")

        except Exception as e:
            print(f"❌ Error processing '{clean_name}': {e}")
            results.append({
                "Cafe Name": cafe,
                "Review Text": "No reviews found for this cafe / website unavailable"
            })

        # 💾 SAVE PROGRESS EVERY 10 CAFES (Prevents data loss during long runs)
        if idx % 10 == 0 or idx == len(cafe_list):
            pd.DataFrame(results).to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
            print(f"💾 Progress saved ({idx}/{len(cafe_list)} completed) -> '{OUTPUT_FILE}'")

    browser.close()

print(f"\n🎉 Done! All reviews saved to '{OUTPUT_FILE}'.")