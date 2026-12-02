# Toon (geroot) voor Home Assistant

[![Openen in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=WickedMaster&repository=toon-rooted-ha-integratie&category=integration)
[![Integratie toevoegen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=toon_rooted)

Zet je geroote Toon rechtstreeks in Home Assistant. Je hebt geen Eneco-account nodig en er gaat niets via de cloud: Home Assistant praat in je eigen netwerk met de Toon, net als de Toon Mobile-app.

© Sunny Utrecht · [ToonRooten.nl](https://toonrooten.nl)

## Wat zit erin

**Thermostaat**
- Kamertemperatuur, ingestelde temperatuur en luchtvochtigheid (Toon 2)
- Standen Comfort, Thuis, Slapen en Weg
- Programma aan/uit: *Automatisch* = programma aan, *Verwarmen* = programma uit
- Brandt de ketel? Dat zie je als *Verwarmen* in de thermostaatkaart
- Volgende programmawissel en de temperatuur die dan komt
- Temperatuur van de standen aanpassen (Comfort, Thuis, Slapen, Weg)
- Vakantie instellen en stoppen (acties `toon_rooted.set_holiday` en `toon_rooted.stop_holiday`)

**Ketel**
- Status: uit, verwarmen, warm water of voorverwarmen
- Modulatie (bij een OpenTherm-ketel)
- Ketelstoring

**Energie**
- Stroomverbruik en teruglevering nu (W), zonnepanelen nu
- Stroom, zon en gas vandaag
- Meterstanden verbruik en teruglevering (normaal en dal), zonnepanelen en gas. Die kun je gebruiken in het **Energie-dashboard**.

**Water** (met de toonWater-app op de Toon)
- Waterverbruik nu, water vandaag en de meterstand (ook voor het Energie-dashboard)

**Luchtkwaliteit** (alleen Toon 2)
- Luchtvochtigheid, eCO2 en TVOC

**Slimme stekkers en rookmelders** (Z-Wave, gekoppeld aan de Toon)
- Stekkers aan en uit zetten, met het vermogen per stekker
- Rookmelders: verbinding, batterij en melding bij een bijna lege batterij

Wat je Toon niet heeft (geen Toon 2, geen water, geen zonnepanelen) komt ook niet in Home Assistant. Philips Hue-lampen zitten er niet in: daarvoor gebruik je de gewone Hue-integratie van Home Assistant.

## Installeren

**Met HACS**
1. Klik bovenaan op **Openen in HACS** (of: HACS → ⋮ → *Aangepaste opslagplaatsen* → `https://github.com/WickedMaster/toon-rooted-ha-integratie`, type *Integratie*).
2. Zoek **Toon (geroot)** en installeer.
3. Herstart Home Assistant.

**Met de hand**
1. Zet de map `custom_components/toon_rooted` in de map `config/custom_components` van Home Assistant.
2. Herstart Home Assistant.

**Toevoegen**
1. Klik bovenaan op **Integratie toevoegen** (of: Instellingen → Apparaten en diensten → *Integratie toevoegen* → **Toon (geroot)**).
2. Vul het IP-adres van je Toon in. Dat staat op de Toon onder Instellingen → Internet.

Tip: geef je Toon in je router een vast IP-adres. Dan blijft de koppeling werken.

## Vakantie (voorbeeld)

```yaml
action: toon_rooted.set_holiday
target:
  entity_id: climate.toon
data:
  end: "2026-12-28 18:00:00"
  temperature: 15
```

## Hoe vaak ververst hij?

- Elke 10 seconden: thermostaat, verbruik, water en stekkers
- Elke minuut: meterstanden, luchtkwaliteit en de temperatuur van de standen
