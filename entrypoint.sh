#!/bin/sh
set -e

if [ -n "$POSTGRES_HOST" ]; then
  echo "Čekam bazu na $POSTGRES_HOST:${POSTGRES_PORT:-5432}..."
  tries=0
  until nc -z "$POSTGRES_HOST" "${POSTGRES_PORT:-5432}" 2>/dev/null; do
    tries=$((tries + 1))
    if [ "$tries" -ge 120 ]; then
      echo "GREŠKA: baza $POSTGRES_HOST nije dostupna ni posle 2 minuta."
      echo "Proveri POSTGRES_HOST, i da su baza i aplikacija u istoj mreži/regionu."
      exit 1
    fi
    sleep 1
  done
fi

python manage.py migrate --noinput
python manage.py createcachetable
python manage.py collectstatic --noinput

if [ "$SEED_DATA" = "1" ]; then
  python manage.py seed
fi

# Testni korisnici (kupac, operater, administrator) i demo porudžbine – SAMO lokalno/za odbranu.
# Njihove lozinke su javne (README), pa se nikad ne prave kad je DEBUG isključen (produkcija).
if [ "$SEED_DEMO" = "1" ]; then
  if [ "$DJANGO_DEBUG" = "1" ]; then
    python manage.py seed_demo
  else
    echo "UPOZORENJE: SEED_DEMO=1 je ignorisan jer je DJANGO_DEBUG=0 (demo nalozi imaju javne lozinke)."
  fi
fi

# Slike sa Wikimedia Commons; greška u mreži ne sme da obori aplikaciju
if [ "$FETCH_IMAGES" = "1" ]; then
  python manage.py fetch_images || echo "Preuzimanje slika nije uspelo – pokreni kasnije: make images"
fi

# Automatski admin nalog ako su zadate varijable (samo prvi put)
if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
  python manage.py createsuperuser --noinput \
    --username "$DJANGO_SUPERUSER_USERNAME" --email "${DJANGO_SUPERUSER_EMAIL:-admin@example.com}" 2>/dev/null \
    || echo "Admin nalog već postoji."
fi

exec "$@"
