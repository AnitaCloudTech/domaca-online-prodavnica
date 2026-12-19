#!/usr/bin/env bash
# Instalira Docker Engine + Compose plugin na Ubuntu 22.04/24.04 (zvanični Docker repozitorijum)
set -euo pipefail

if command -v docker >/dev/null 2>&1; then
  echo "Docker je već instaliran: $(docker --version)"
  exit 0
fi

sudo apt-get update
sudo apt-get install -y ca-certificates curl git make openssl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

sudo usermod -aG docker "$USER"
sudo systemctl enable --now docker

echo
echo "Docker instaliran. Odjavi se i ponovo prijavi (ili pokreni: newgrp docker) da bi radio bez sudo."
