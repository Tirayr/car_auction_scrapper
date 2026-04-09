# Auto Auction Scraper (Copart & IAAI)

An automated data pipeline that continuously monitors Copart and IAAI for upcoming 2022+ Lexus NX Hybrid auctions. The scrapers utilize Playwright with stealth techniques to dynamically extract auction data, sort it chronologically within a custom 3-day lookahead window, and deliver a unified and formatted report to a Telegram bot.

## Features

- **Dual-Platform Monitoring:** Scrapes both Copart and IAAI sequentially in a single execution.
- **Advanced Scraping:** Uses Headless Playwright with stealth configurations to bypass Cloudflare and bot-protection algorithms.
- **Dynamic Filtering:** Only surfaces vehicles actively scheduled to auction in the next 3 days.
- **Unified Telegram Delivery:** Merges data from both platforms, sorts ascending by auction launch date, and formats cleanly.
- **Cloud-Native Deployment:** Includes a Dockerfile natively optimized for Google Cloud Run container execution.

## Prerequisites

1. **Python 3.10+** (if running locally)
2. **Google Cloud CLI (`gcloud`)** installed and authenticated (for deployment).
3. **Telegram credentials:**
   - `TELEGRAM_TOKEN`: Grabbed from [@BotFather](https://t.me/BotFather)
   - `TELEGRAM_CHAT_ID`: Your personal chat ID (e.g. from [@userinfobot](https://t.me/userinfobot))

## Local Development

If you want to run the scraper on your local laptop before deploying to the cloud:

```bash
# 1. Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Install Playwright Chromium binaries (important!)
playwright install chromium

# 4. Export Telegram variables
export TELEGRAM_TOKEN="your_token_here"
export TELEGRAM_CHAT_ID="your_chat_id_here"

# 5. Run the script!
python main.py
```

## Cloud Deployment

Deploying the service to **Google Cloud Run** and scheduling it via **Google Cloud Scheduler** is completely automated via the included `deploy.sh` wrapper script.

### One-Click Deploy
```bash
./deploy.sh
```

**What the deployment script does:**
1. Builds the Playwright Python container image automatically.
2. Pushes the Docker container layer to Google Artifact Registry.
3. Provision a **Google Cloud Run Job** named `copart-daily-scraper` allocating 2GiB of memory.
4. Generates a **Google Cloud Scheduler** trigger that executes the job exactly twice a day (09:00 and 20:00 Armenian Time / Asia/Yerevan).

### Manually Triggering the Job in Cloud
If you ever want to force execute the scraper strictly outside of its normal daily schedule, use:
```bash
gcloud run jobs execute copart-daily-scraper --region us-central1
```

## Architecture Notes
- **Copart Extraction:** Copart's HTML DOM is highly dynamic and subject to volatile changes. Instead of parsing traditional messy UI elements, the scraper cleanly hooks into the robust underlying JSON API `lotSearchResults` payload intercepted natively by Playwright via Cloudflare boundaries.
- **IAAI Extraction:** IAAI hides their robust technical vehicle data clearly serialized as JSON inside a hidden DOM input node named `VehicleDetails`. Similar to Copart, the script accurately targets this JSON data array and merges it with the corresponding public "Stock #" cleanly parsed visually from the results rows.
