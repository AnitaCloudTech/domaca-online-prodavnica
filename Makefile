# Prečice za Ubuntu/Linux.  Pokreni:  make help
DC      = docker compose
DC_PROD = docker compose -f docker-compose.prod.yml

.PHONY: help env up down logs shell migrate seed admin test psql \
        prod-up prod-up-rds prod-down prod-logs backup semgrep semgrep-local images images-force test-email trivy trivy-image trivy-config

help:
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

env: ## Napravi .env iz primera i generiše SECRET_KEY
	@test -f .env || (cp .env.example .env && \
	  sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$$(openssl rand -base64 48 | tr -d '\n/+=')|" .env && \
	  echo ".env napravljen – promeni lozinke u njemu")

up: env ## Lokalno pokretanje (http://localhost:8000)
	$(DC) up --build -d
	@echo "Prodavnica: http://localhost:8000   Admin: http://localhost:8000/admin"

down: ## Zaustavi lokalne kontejnere
	$(DC) down

logs: ## Prati logove
	$(DC) logs -f web

shell: ## Django shell
	$(DC) exec web python manage.py shell

migrate: ## Napravi i primeni migracije
	$(DC) exec web python manage.py makemigrations
	$(DC) exec web python manage.py migrate

seed: ## Ubaci probne proizvode
	$(DC) exec web python manage.py seed

images: ## Preuzmi slike proizvoda sa Wikimedia Commons (samo za one bez slike)
	$(DC) exec web python manage.py fetch_images

images-force: ## Ponovo preuzmi sve slike (zamenjuje postojeće)
	$(DC) exec web python manage.py fetch_images --force

test-email: ## Pošalji probni mejl: make test-email TO=tvoj@email.com
	$(DC) exec web python manage.py sendtestemail $(TO)

admin: ## Napravi admin nalog ručno
	$(DC) exec web python manage.py createsuperuser

test: ## Pokreni testove
	$(DC) exec web python manage.py test

psql: ## Uđi u PostgreSQL konzolu
	$(DC) exec db psql -U $${POSTGRES_USER:-prodavnica} -d $${POSTGRES_DB:-prodavnica}

prod-up: ## Produkcija sa bazom u kontejneru (EC2)
	$(DC_PROD) --profile localdb up --build -d

prod-up-rds: ## Produkcija sa AWS RDS bazom
	$(DC_PROD) up --build -d

prod-down: ## Zaustavi produkciju
	$(DC_PROD) --profile localdb down

prod-logs: ## Logovi produkcije
	$(DC_PROD) logs -f

backup: ## Backup baze u ./backups
	@mkdir -p backups
	$(DC_PROD) --profile localdb exec -T db sh -c 'pg_dump -U $$POSTGRES_USER $$POSTGRES_DB' | gzip > backups/db_$$(date +%F_%H%M).sql.gz
	@ls -lh backups | tail -n 3

SEMGREP_IMAGE ?= semgrep/semgrep:latest

semgrep: ## Bezbednosna provera koda (naša pravila + zvanični Django/Python/Docker skupovi)
	docker run --rm -v "$(CURDIR):/src" -w /src $(SEMGREP_IMAGE) semgrep scan \
	  --config .semgrep.yml --config p/django --config p/python \
	  --config p/dockerfile --config p/secrets --metrics=off --error

semgrep-local: ## Samo pravila iz .semgrep.yml (radi i bez interneta, posle prvog preuzimanja image-a)
	docker run --rm -v "$(CURDIR):/src" -w /src $(SEMGREP_IMAGE) semgrep scan \
	  --config .semgrep.yml --metrics=off --error

TRIVY_IMAGE ?= aquasec/trivy:0.76.0
TRIVY = docker run --rm -v "$(HOME)/.cache/trivy:/root/.cache/" -v "$(CURDIR):/src" -w /src $(TRIVY_IMAGE)
# Baza ranjivosti ima ~150 MB; na sporijoj vezi podrazumevanih 5 min nije dovoljno
TRIVY_TIMEOUT ?= 30m

trivy: trivy-config trivy-image ## Trivy: konfiguracija, tajne i propusti u Docker image-u

trivy-config: ## Trivy: Dockerfile, compose i tajni ključevi u kodu
	$(TRIVY) config --timeout $(TRIVY_TIMEOUT) --exit-code 1 --severity MEDIUM,HIGH,CRITICAL .
	$(TRIVY) fs --timeout $(TRIVY_TIMEOUT) --scanners secret --exit-code 1 --skip-files .env --skip-dirs media,staticfiles,backups,.venv .

trivy-image: ## Trivy: poznati propusti u Linux paketima i Python bibliotekama image-a
	$(DC) build web
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$(HOME)/.cache/trivy:/root/.cache/" \
	  -v "$(CURDIR)/.trivyignore:/.trivyignore:ro" $(TRIVY_IMAGE) image --timeout $(TRIVY_TIMEOUT) \
	  --ignorefile /.trivyignore --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 \
	  $$($(DC) config --images | grep -- '-web$$')   # ime slike zavisi od imena foldera
