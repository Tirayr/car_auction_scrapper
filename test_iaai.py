from playwright.sync_api import sync_playwright
from playwright_stealth import stealth_sync
import json

def test_iaai():
    # Use the link without date filter that the user provided
    url = "https://www.iaai.com/Search?url=yDlpf9TzwezUx9aKxaTKeiiqAdyeXoxKfde2sl9vy38%3d"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox'])
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080}
        )
        page = context.new_page()
        stealth_sync(page)

        def handle_response(response):
            if "iaai.com" in response.url and response.status == 200:
                content_type = response.headers.get("content-type", "")
                if "application/json" in content_type:
                    try:
                        data = response.json()
                        str_data = json.dumps(data)
                        if "Lexus" in str_data or "NX" in str_data or "NX 350" in str_data:
                            print(f"--- MATCHING JSON FOUND at {response.url} ---")
                            print(str_data[:2000])
                    except:
                        pass
        
        page.on("response", handle_response)
        print("Navigating to IAAI...")
        try:
            page.goto(url, wait_until="networkidle", timeout=45000)
            page.wait_for_timeout(5000)
        except Exception as e:
            print("Error navigating:", e)

        with open("iaai_dump.html", "w", encoding="utf-8") as f:
            f.write(page.content())
        print("Done writing HTML.")
            
        browser.close()

if __name__ == "__main__":
    test_iaai()
