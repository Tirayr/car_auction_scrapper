#!/bin/bash

# Ensure gcloud is configured
if ! command -v gcloud &> /dev/null
then
    echo "gcloud could not be found. Please install the Google Cloud CLI."
    exit 1
fi

# Fetch current project
PROJECT_ID=$(gcloud config get-value project)
if [ -z "$PROJECT_ID" ]; then
    echo "No Google Cloud project set. Run: gcloud config set project [YOUR_PROJECT_ID]"
    exit 1
fi

echo "Using Project: $PROJECT_ID"

# Enable required APIs
echo "Enabling necessary Google Cloud APIs..."
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  cloudscheduler.googleapis.com

REGION="us-central1"
SERVICE_NAME="copart-daily-scraper"
REPO_NAME="copart-repo"
IMAGE_URL="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/${SERVICE_NAME}"

# Step 0: Ensure Artifact Registry repository exists
gcloud artifacts repositories describe ${REPO_NAME} --location=${REGION} &> /dev/null
if [ $? -ne 0 ]; then
    echo "Creating Artifact Registry repository: ${REPO_NAME}"
    gcloud artifacts repositories create ${REPO_NAME} \
      --repository-format=docker \
      --location=${REGION} \
      --description="Docker repository for Copart Scraper"
fi

# Step 1: Build the image using Cloud Build
echo "Building the Docker image via Cloud Build..."
gcloud builds submit --tag ${IMAGE_URL} .

# Ask for Telegram tokens if they want to apply them now
read -p "Enter your Telegram Bot Token (leave empty if unchanged): " TELEGRAM_TOKEN
read -p "Enter your Telegram Chat ID (leave empty if unchanged): " TELEGRAM_CHAT_ID

# Prepare env string
ENV_ARGS=""
if [ -n "$TELEGRAM_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
    ENV_ARGS="--set-env-vars TELEGRAM_TOKEN=${TELEGRAM_TOKEN},TELEGRAM_CHAT_ID=${TELEGRAM_CHAT_ID}"
fi

# Step 2: Deploy or Update Cloud Run Job
echo "Deploying the Cloud Run Job..."
# memory set to 2Gi because headless chromium requires some resources
gcloud beta run jobs create ${SERVICE_NAME} \
    --image ${IMAGE_URL} \
    --region ${REGION} \
    --tasks 1 \
    --max-retries 1 \
    --memory 2Gi \
    $ENV_ARGS 2>/dev/null || \
gcloud beta run jobs update ${SERVICE_NAME} \
    --image ${IMAGE_URL} \
    --region ${REGION} \
    $ENV_ARGS

# Step 3: Setup Google Cloud Scheduler
echo "Creating/Updating Cloud Scheduler Trigger..."
SERVICE_ACCOUNT="scheduler-invoker"
gcloud iam service-accounts describe ${SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com &> /dev/null
if [ $? -ne 0 ]; then
    echo "Creating service account for scheduler..."
    gcloud iam service-accounts create ${SERVICE_ACCOUNT} --display-name "Cloud Scheduler Invoker"
    gcloud projects add-iam-policy-binding ${PROJECT_ID} \
        --member="serviceAccount:${SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com" \
        --role="roles/run.invoker"
fi

# We use the run.googleapis.com jobs URI to trigger the run
JOB_URI="https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/${SERVICE_NAME}:run"

gcloud scheduler jobs create http ${SERVICE_NAME}-trigger \
    --location ${REGION} \
    --schedule="0 9,20 * * *" \
    --time-zone="Asia/Yerevan" \
    --uri="${JOB_URI}" \
    --http-method POST \
    --oauth-service-account-email="${SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com" 2>/dev/null || \
gcloud scheduler jobs update http ${SERVICE_NAME}-trigger \
    --location ${REGION} \
    --schedule="0 9,20 * * *" \
    --time-zone="Asia/Yerevan" \
    --uri="${JOB_URI}" \
    --http-method POST \
    --oauth-service-account-email="${SERVICE_ACCOUNT}@${PROJECT_ID}.iam.gserviceaccount.com"

echo "========================================="
echo "Deployment Complete!"
echo "Your scraper will run twice a day (at 09:00 and 20:00 Armenian Time)."
echo "You can trigger a manual run right now using:"
echo "gcloud beta run jobs execute ${SERVICE_NAME} --region ${REGION}"
echo "========================================="
