# Sopstvene slike proizvoda

Ovde stavi sliku nazvanu po slug-u proizvoda: `livadski-med.jpg`, `propolis-kapi.jpg`, `sir-iz-kace.jpg`
(dozvoljeno i .jpeg, .png, .webp). Komanda `fetch_images` je koristi pre Wikimedia Commons-a,
iseče je na 4:5 (800x1000) i sačuva. Pošto je u repozitorijumu, ulazi u Docker image i ostaje
i posle restarta na Render-u (tamo se ručno otpremljene slike brišu).

Ako slika nije tvoja, napravi i `<slug>.txt`:
prvi red je autor i licenca (npr. `Pera Perić / CC BY-SA 4.0, Wikimedia Commons`), drugi je link izvora.
Bez .txt fajla piše „Fotografija: autorka projekta”.
