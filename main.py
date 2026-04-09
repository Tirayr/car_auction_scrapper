import os
import json
import logging
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright
from playwright_stealth import stealth_sync
import requests

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def get_dynamic_search_url():
    now = datetime.utcnow()
    end_date = now + timedelta(days=3)
    
    start_str = now.strftime('%Y-%m-%dT00:00:00Z')
    end_str = end_date.strftime('%Y-%m-%dT23:59:59Z')
    
    date_filter = f"%5B%5C%22{start_str}%5C%22%20TO%20%5C%22{end_str}%5C%22%5D"
    url = f"https://www.copart.com/lotSearchResults?free=true&query=%20lexus%20nx&qId=71f9dd98-b530-476e-bdd0-ee359eae9a9b-1775222893024&index=0&searchCriteria=%7B%22query%22:%5B%22lexus%20nx%22%5D,%22filter%22:%7B%22FUEL%22:%5B%22fuel_type_desc:%5C%22ELECTRIC%20AND%20GAS%20HYBRID%5C%22%22,%22fuel_type_desc:%5C%22HYBRID%20ENGINE%5C%22%22%5D,%22SDAT%22:%5B%22auction_date_utc:{date_filter}%22%5D,%22YEAR%22:%5B%22lot_year:%5B2022%20TO%202027%5D%22%5D%7D,%22sort%22:%5B%22salelight_priority%20asc%22,%22member_damage_group_priority%20asc%22,%22auction_date_type%20desc%22,%22auction_date_utc%20asc%22%5D,%22watchListOnly%22:false,%22searchName%22:%22%22,%22freeFormSearch%22:true%7D"
    return url

bot_token = os.environ.get('TELEGRAM_TOKEN')
chat_id = os.environ.get('TELEGRAM_CHAT_ID')

def send_telegram_message(text):
    if not bot_token or not chat_id:
        logger.warning("Telegram credentials not set. Message not sent.")
        return
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    try:
        r = requests.post(url, json=payload)
        r.raise_for_status()
        logger.info("Telegram message sent successfully.")
    except Exception as e:
        logger.error(f"Error sending Telegram message: {e}")

def convert_ms_to_datetime(ms):
    return datetime.fromtimestamp(ms / 1000.0)

def scrape_copart():
    results = []
    
    with sync_playwright() as p:
        # Launch Chromium headless
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox'])
        # Add a common User-Agent to avoid early detection
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.6312.59 Safari/537.36',
            viewport={'width': 1920, 'height': 1080}
        )
        page = context.new_page()
        stealth_sync(page)

        api_data_list = []
        
        # Intercept the exact JSON response that populates the Copart page
        def handle_response(response):
            if "/public/lots/search" in response.url and response.status == 200:
                try:
                    data = response.json()
                    if 'data' in data and 'results' in data['data']:
                        api_data_list.append(data)
                        logger.info("Successfully identified underlying API response")
                except Exception as e:
                    pass
        
        page.on("response", handle_response)
        
        target_url = get_dynamic_search_url()
        logger.info(f"Navigating to {target_url}")
        try:
            page.goto(target_url, wait_until="networkidle", timeout=60000)
            # Wait for grid to load to guarantee the API call is processed
            page.wait_for_selector('table tbody tr', timeout=30000)
        except Exception as e:
            logger.error(f"Error during navigation/waiting: {e}. We may have hit Cloudflare or no results were found.")
            
        if api_data_list:
            # Get the last captured data response
            api_data = api_data_list[-1]
            lot_results = api_data['data']['results'].get('content', [])
            logger.info(f"Successfully unpacked {len(lot_results)} raw results from internal API.")
            
            for lot in lot_results:
                lot_number = lot.get('ln')
                year = lot.get('lcy')
                make = lot.get('mkn')
                model_detailed = lot.get('lmtd') or lot.get('lm')
                sale_date_ms = lot.get('ad') # Auction Date in milliseconds
                
                # If sale_date_ms is None or 0, it is usually a "Future" date not scheduled yet
                if not sale_date_ms:
                    continue
                    
                sale_date = convert_ms_to_datetime(sale_date_ms)
                
                results.append({
                    'title': f"{year} {make} {model_detailed}",
                    'lot_number': lot_number,
                    'sale_date': sale_date.strftime('%Y-%m-%d %H:%M'),
                    'url': f"https://www.copart.com/lot/{lot_number}",
                    'source': 'Copart'
                })
        else:
            logger.warning("Failed to hook into the API data. Playwright could only see the HTML.")
            # Basic DOM parsing fallback could be implemented here as an attempt to recover, 
            # but date calculations are harder because Copart uses localization
            
        browser.close()
        
    # Sort the Copart list by sale date ascending
    results.sort(key=lambda x: x['sale_date'])
    return results

def scrape_iaai():
    # User provided IAAI filtration URL (This Week + Next Week)
    IAAI_URL = "https://www.iaai.com/Search?url=6OuvTZVXLDiVJgPtk1%2bGtut7EHcPK2sGnla09cyXSlA%3d"
    results = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-setuid-sandbox'])
        context = browser.new_context(
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36',
            viewport={'width': 1920, 'height': 1080}
        )
        page = context.new_page()
        stealth_sync(page)
        
        logger.info(f"Navigating to IAAI URL")
        try:
            page.goto(IAAI_URL, wait_until="networkidle", timeout=60000)
            page.wait_for_selector('#VehicleDetails', timeout=30000)
        except Exception as e:
            logger.error(f"Error loading IAAI: {e}")
            
        try:
            vehicle_details_str = page.evaluate('() => document.getElementById("VehicleDetails").value')
            if vehicle_details_str:
                import json
                vehicle_details = json.loads(vehicle_details_str)
                logger.info(f"Successfully unpacked {len(vehicle_details)} IAAI results.")
                
                info_map = {}
                for row in page.locator('.table-row-border').all():
                    link_loc = row.locator('h4.heading-7.rtl-disabled a')
                    if link_loc.count() > 0:
                        href = link_loc.first.get_attribute('href')
                        if href:
                            lot_id = href.split('/')[-1]
                            title = link_loc.first.inner_text().strip()
                            
                            stock_num = lot_id.split('~')[0]
                            stock_loc = row.locator('span.data-list__value[title^="Stock #"]')
                            if stock_loc.count() > 0:
                                stock_text = stock_loc.first.inner_text().strip()
                                if stock_text:
                                    stock_num = stock_text
                                    
                            info_map[lot_id] = {"title": title, "stock_num": stock_num}
                
                now = datetime.utcnow()
                max_days_ahead = 3
                
                for v in vehicle_details:
                    vid = v.get('Id')
                    auction_date_str = v.get('AuctionDate')
                    if not auction_date_str:
                        continue
                        
                    try:
                        auction_dt = datetime.strptime(auction_date_str, '%Y-%m-%dT%H:%M:%S%z')
                        days_diff = (auction_dt.date() - now.date()).days
                        if 0 <= days_diff <= max_days_ahead:
                            info = info_map.get(vid, {})
                            title = info.get("title", f"IAAI Vehicle {vid}")
                            lot_number = info.get("stock_num", vid.split('~')[0])
                            
                            results.append({
                                'title': title,
                                'lot_number': lot_number,
                                'sale_date': auction_dt.strftime('%Y-%m-%d %H:%M'),
                                'url': f"https://www.iaai.com/VehicleDetail/{vid}",
                                'source': 'IAAI'
                            })
                    except Exception as e:
                        logger.error(f"Date parsing error in IAAI: {e}")
                        
        except Exception as e:
            logger.error(f"Failed to extract IAAI data: {e}")
            
        browser.close()
        
    return results

def main():
    logger.info("Starting Copart & IAAI Scraper Job")
    copart_lots = scrape_copart()
    iaai_lots = scrape_iaai()
    
    upcoming_lots = copart_lots + iaai_lots
    upcoming_lots.sort(key=lambda x: x['sale_date'])
    
    if upcoming_lots:
        message = "🚗 <b>Upcoming Copart & IAAI Auctions (Next 3 Days)</b>\n\n"
        for lot in upcoming_lots:
            message += f"<b>{lot['title']}</b> ({lot['source']})\n"
            message += f"Lot: {lot['lot_number']}\n"
            message += f"Auction Date: {lot['sale_date']}\n"
            message += f"🔗 <a href='{lot['url']}'>View Link</a>\n\n"
            
        print("\n--- MESSAGE CONTENT ---\n" + message + "\n-----------------------\n")
        send_telegram_message(message)
        logger.info(f"Found {len(upcoming_lots)} lots and sent notification.")
    else:
        logger.info("No upcoming lots found in the next 3 days for both platforms.")
        # Optional: You can uncomment below to receive a message even when 0 lots are found
        # send_telegram_message("🔎 Scraper ran successfully: No upcoming lots found for Lexus NX Hybrid in the next 3 days.")

if __name__ == "__main__":
    main()
