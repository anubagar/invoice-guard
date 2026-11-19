"""Synthetic vendor master list and pre-paid ledger for Invoice Guard.
All names, addresses and IBANs are fake. IBAN checksums are valid, accounts do not exist."""
import random
import string

REF_DATE = "2026-11-19"   # the 'today' used to decide what counts as a future date

COUNTRIES = {  # code: (IBAN length, BBAN builder, currency, city)
    "DE": (22, lambda r: "".join(r.choices(string.digits, k=18)), "EUR", "BERLIN"),
    "GB": (22, lambda r: "".join(r.choices(string.ascii_uppercase, k=4)) + "".join(r.choices(string.digits, k=14)), "GBP", "LONDON"),
    "NL": (18, lambda r: "".join(r.choices(string.ascii_uppercase, k=4)) + "".join(r.choices(string.digits, k=10)), "EUR", "AMSTERDAM"),
    "FR": (27, lambda r: "".join(r.choices(string.digits, k=23)), "EUR", "PARIS"),
    "ES": (24, lambda r: "".join(r.choices(string.digits, k=20)), "EUR", "MADRID"),
}

VENDOR_NAMES = [
    "Nordic Trading GmbH", "Alpha Logistics Ltd", "Blue Ocean Foods BV", "Metro Steel SA",
    "Apex Software SL", "Green Energy GmbH", "Harbor Freight Ltd", "Silver Line BV",
    "Orion Packaging SA", "Delta Components SL", "Summit Office Supply GmbH", "Redwood Timber Ltd",
    "Bright Print BV", "Cobalt Chemicals SA", "Iron Bridge Tools SL", "Lakeside Catering GmbH",
    "Pioneer Cleaning Ltd", "Quartz Electronics BV", "Sunrise Textiles SA", "Vertex Consulting SL",
    "Maple Stationery GmbH", "Falcon Couriers Ltd", "Crystal Water BV", "Granite Works SA",
    "Zenith Media SL",
]
FAKE_NAMES = [  # NOT in the master list -> used for the unknown-vendor cases
    "Shadow Imports Ltd", "Quick Cash Supplies GmbH", "Nova Trade Partners BV",
    "Eclipse Services SA", "Phantom Goods SL", "Rapid Invoice Co Ltd",
]
STREETS = ["Hauptstrasse", "High Street", "Rue de la Paix", "Calle Mayor", "Kerkstraat", "Bahnhofstrasse"]
ACCENTS = [(30, 60, 120), (20, 100, 80), (120, 40, 40), (70, 70, 70), (90, 50, 130)]


def iban_check_digits(country, bban):
    n = int("".join(str(int(c, 36)) for c in bban + country + "00"))
    return f"{98 - n % 97:02d}"


def make_iban(country, rng):
    bban = COUNTRIES[country][1](rng)
    return country + iban_check_digits(country, bban) + bban


def iban_valid(iban):
    iban = iban.replace(" ", "").upper()
    cc = iban[:2]
    if cc not in COUNTRIES or len(iban) != COUNTRIES[cc][0]:
        return False
    return int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1


def make_vendor(vendor_id, name, rng):
    cc = rng.choice(list(COUNTRIES))
    return {
        "vendor_id": vendor_id,
        "name": name,
        "address": [f"{rng.randint(1, 199)} {rng.choice(STREETS)}".upper(),
                    f"{COUNTRIES[cc][3]} {rng.randint(10000, 99999)}"],
        "country": cc,
        "iban": make_iban(cc, rng),
        "currency": COUNTRIES[cc][2],
        "approval_limit": rng.choice([5000, 10000, 25000, 50000]),
        "prefix": "".join(w[0] for w in name.split()[:3]).upper(),
        "accent": rng.choice(ACCENTS),
        "title_right": rng.random() < 0.5,
    }


def build_vendors(rng):
    return [make_vendor(f"V{i+1:03d}", n, rng) for i, n in enumerate(VENDOR_NAMES)]


def build_fake_vendor(rng):
    v = make_vendor("UNKNOWN", rng.choice(FAKE_NAMES), rng)
    v["approval_limit"] = 10000
    return v


def invoice_number(vendor, rng):
    return f"INV-{vendor['prefix']}-{rng.randint(10000, 99999)}"


def build_ledger(vendors, rng, per_vendor=20):
    """Already-paid invoice numbers per vendor (used to create duplicate-invoice cases)."""
    return {v["vendor_id"]: [invoice_number(v, rng) for _ in range(per_vendor)] for v in vendors}
