#!/usr/bin/env bash
# scripts/deploy.sh
# Builds, tags, pushes to ECR, and rolls out on the target EC2 instance.
#
# Required env vars:
#   AWS_ACCOUNT_ID, AWS_REGION, EC2_HOST, EC2_USER, EC2_SSH_KEY

set -euo pipefail

APP_NAME="auth-system"
AWS_REGION="${AWS_REGION:-us-east-1}"
GIT_SHA=$(git rev-parse --short HEAD)
IMAGE_TAG="${GIT_SHA}"
ECR_REPO="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${APP_NAME}"

echo "==> Logging in to ECR..."
aws ecr get-login-password --region "${AWS_REGION}" \
  | docker login --username AWS --password-stdin "${ECR_REPO}"

echo "==> Building image..."
docker build --target runtime -t "${APP_NAME}:${IMAGE_TAG}" .

echo "==> Tagging & pushing..."
docker tag "${APP_NAME}:${IMAGE_TAG}" "${ECR_REPO}:${IMAGE_TAG}"
docker tag "${APP_NAME}:${IMAGE_TAG}" "${ECR_REPO}:latest"
docker push "${ECR_REPO}:${IMAGE_TAG}"
docker push "${ECR_REPO}:latest"

echo "==> Deploying to EC2 (${EC2_HOST})..."
ssh -i "${EC2_SSH_KEY}" -o StrictHostKeyChecking=no "${EC2_USER}@${EC2_HOST}" bash <<EOF
  set -e
  cd ~/auth-system

  # Pull latest compose file from repo (or copy via scp beforehand)
  export DOCKER_IMAGE="${ECR_REPO}:${IMAGE_TAG}"

  aws ecr get-login-password --region "${AWS_REGION}" \
    | docker login --username AWS --password-stdin "${ECR_REPO}"

  docker compose -f docker-compose.prod.yml pull api
  docker compose -f docker-compose.prod.yml up -d --no-deps api

  # Run pending migrations
  docker compose -f docker-compose.prod.yml exec api \
    alembic upgrade head

  echo "Deployment complete: ${IMAGE_TAG}"
EOF

echo "==> Done!"
