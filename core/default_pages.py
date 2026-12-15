"""Početni tekstovi stranica. NACRT: pre puštanja prodavnice u rad tekst treba da proveri pravnik ili knjigovođa."""

USLOVI = """## Opšte odredbe
Ovi uslovi važe za kupovinu u internet prodavnici Domaća radnja. Podaci o prodavcu navedeni su na vrhu ove stranice. Potvrdom porudžbine potvrđujete da ste pročitali i prihvatili ove uslove.

## Poručivanje
Porudžbinu pravite tako što proizvode dodate u korpu i popunite podatke za isporuku. Posle porudžbine na vašu e-poštu stiže potvrda prijema. Pre slanja vas pozivamo telefonom da potvrdimo porudžbinu i adresu.
Ako neki proizvod u međuvremenu ne bude dostupan, obavestićemo vas i ponuditi zamenu ili otkazivanje tog dela porudžbine.

## Cene
Cene su iskazane u dinarima (RSD) i važe u trenutku potvrde porudžbine. Trošak dostave prikazan je posebno u korpi i u potvrdi porudžbine, pre nego što porudžbinu potvrdite.

## Plaćanje
Plaćanje je pouzećem: iznos porudžbine sa dostavom plaćate kuriru prilikom preuzimanja paketa.

## Isporuka
Isporuka se vrši kurirskom službom na teritoriji Republike Srbije. Rok isporuke je naveden na stranici Dostava i plaćanje. Prilikom preuzimanja proverite da li je paket oštećen. Ako jeste, sačinite zapisnik sa kurirom i javite nam se.

## Pravo na odustanak
Kao potrošač imate pravo da odustanete od ugovora zaključenog na daljinu u roku od 14 dana od dana prijema robe, bez navođenja razloga. Izjavu o odustanku pošaljite na kontakt e-poštu prodavca. Trošak vraćanja robe snosi kupac. Novac vraćamo bez odlaganja, a najkasnije u roku od 14 dana od prijema izjave o odustanku.
Pravo na odustanak ne postoji za:
- robu koja je podložna brzom kvarenju ili ima kratak rok trajanja, kao što su sir, kajmak i drugi sveži proizvodi;
- robu u zapečaćenom pakovanju koja je otpakovana posle isporuke i ne može se vratiti iz zdravstvenih ili higijenskih razloga, kao što su otvorene tegle zimnice i meda.

## Reklamacije
Ako proizvod nije saobrazan porudžbini (oštećen je, istekao mu je rok trajanja ili nije onaj koji ste poručili), javite nam se na kontakt e-poštu ili telefon i navedite broj porudžbine. Fotografija proizvoda nam pomaže da reklamaciju brže rešimo. Reklamacije rešavamo u rokovima propisanim Zakonom o zaštiti potrošača i vodimo evidenciju primljenih reklamacija.

## Rešavanje sporova
Ako spor ne rešimo dogovorom, možete pokrenuti postupak vansudskog rešavanja potrošačkog spora pred telom koje se nalazi na listi koju vodi ministarstvo nadležno za poslove trgovine.

## Izmene uslova
Prodavac može izmeniti ove uslove. Na porudžbinu se primenjuju uslovi koji su važili u trenutku njene potvrde.
"""

PRIVATNOST = """## Ko obrađuje vaše podatke
Rukovalac podacima je prodavac čiji su podaci navedeni na vrhu ove stranice. Za sva pitanja o podacima o ličnosti pišite na kontakt e-poštu.

## Koje podatke prikupljamo
- Kada poručujete: ime, prezime, e-poštu, telefon, adresu za isporuku i napomenu uz porudžbinu.
- Kada otvorite nalog: korisničko ime, ime, prezime i e-poštu. Lozinku ne čuvamo u čitljivom obliku, već samo njen bezbednosni otisak.
- Kada se prijavljujete: IP adresu, privremeno i samo radi zaštite naloga od pogađanja lozinke.

## Zašto ih koristimo
Podatke koristimo da bismo izvršili porudžbinu: isporučili robu, kontaktirali vas oko isporuke i rešili eventualnu reklamaciju. Deo podataka čuvamo zato što to zahtevaju računovodstveni propisi, a IP adresu radi bezbednosti sajta.

## Kome ih dajemo
- Kurirskoj službi: ime, adresu, telefon i iznos za naplatu, da bi isporučila paket.
- Pružaocu usluge servera i slanja e-pošte, koji podatke obrađuje samo po našem nalogu.
Vaše podatke ne prodajemo i ne koristimo ih za reklame.

## Koliko dugo ih čuvamo
Podatke o porudžbinama čuvamo onoliko koliko propisi zahtevaju. Nalog i podatke iz njega čuvamo dok ne zatražite brisanje.

## Kolačići
Koristimo samo kolačiće neophodne za rad prodavnice: za korpu, za prijavu na nalog i za zaštitu formulara. Ne koristimo kolačiće za analitiku ni oglašavanje. Fontove i ostale delove sajta učitavamo sa sopstvenog servera.

## Vaša prava
Imate pravo da zatražite pristup svojim podacima, njihovu ispravku ili brisanje, ograničenje obrade, kao i da podnesete prigovor. Zahtev pošaljite na kontakt e-poštu. Ako smatrate da su vaša prava povređena, možete podneti pritužbu Povereniku za informacije od javnog značaja i zaštitu podataka o ličnosti.
"""

DOSTAVA = """## Kako šaljemo
Pakete šaljemo kurirskom službom na adrese u celoj Srbiji. Pre slanja vas pozivamo da potvrdimo porudžbinu. Proizvode pakujemo na dan slanja, a tegle zaštićene od loma.

## Plaćanje
Plaćate pouzećem, kuriru prilikom preuzimanja paketa. Iznos za plaćanje je zbir proizvoda i dostave, i vidite ga u korpi i u potvrdi porudžbine.

## Preuzimanje
Pre nego što potpišete prijem, proverite da paket nije oštećen. Ako jeste, sačinite zapisnik sa kurirom i javite nam se istog dana.
"""

KONTAKT = """Pišite nam ili nas pozovite za pitanja o proizvodima, porudžbinama i isporuci. Ako se javljate zbog porudžbine, navedite njen broj, jer tako brže pronalazimo sve podatke.
"""

PAGES = [
    {"slug": "uslovi-kupovine", "title": "Uslovi kupovine", "body": USLOVI, "show_seller_info": True, "order": 1},
    {"slug": "dostava-i-placanje", "title": "Dostava i plaćanje", "body": DOSTAVA, "show_shipping_info": True, "order": 2},
    {"slug": "privatnost", "title": "Politika privatnosti", "body": PRIVATNOST, "show_seller_info": True, "order": 3},
    {"slug": "kontakt", "title": "Kontakt", "body": KONTAKT, "show_seller_info": True, "order": 4},
]
