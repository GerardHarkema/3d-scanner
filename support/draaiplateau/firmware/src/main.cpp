// Draaiplateau met 28BYJ-48 en ULN2003, aangestuurd met G-codes over USB (115200 baud).
//
// De draaias heet A, in graden. X mag ook, voor programma's die geen A kennen.
// Elke regel krijgt "ok" als de opdracht KLAAR is, dus na een G0/G1 pas als het plateau stilstaat.
// Uitleg en voorbeelden: zie ../HANDLEIDING.md

#include <Arduino.h>
#include <EEPROM.h>

// ---------------------------------------------------------------- instellingen
const uint8_t IN1 = 8, IN2 = 9, IN3 = 10, IN4 = 11;           // naar J1 van de driver
const float OVERBRENGING = 128.0 / 16.0;                      // tandwielen
const float HALVE_STAPPEN = 64.0 * 63.68395;                  // per omwenteling van de motoras

struct Instellingen {
  uint16_t merk;
  float stappen;        // M92  halve stappen per graad van het plateau, negatief = andere kant op
  float maxSnelheid;    // M203 graden per minuut
  float versnelling;    // M201 graden per seconde^2
  uint16_t uitNa;       // M84 S  spoelen uit na zoveel seconden stilstand, 0 = nooit
};
const uint16_t MERK = 0xD701;
const Instellingen STANDAARD = {MERK, HALVE_STAPPEN * OVERBRENGING / 360.0, 600, 10, 2};

Instellingen in;
float snelheid = 300;                                         // F, graden per minuut
bool relatief = false;

// ---------------------------------------------------------------- motor
// Halve stappen: IN1, IN1+IN2, IN2, ... (bit 0 = IN1)
const uint8_t FASEN[8] = {0b0001, 0b0011, 0b0010, 0b0110, 0b0100, 0b1100, 0b1000, 0b1001};
const float START2 = 200.0 * 200.0;                           // vanuit stilstand 200 stappen/s (in het kwadraat)

long positie = 0, doel = 0;                                   // halve stappen
float nulpunt = 0;                                            // graden bij positie 0 (G92)
float v2 = START2, v2max = START2, twee_a = 0;                // stappen^2/s^2
unsigned long vorigeStap = 0, stilSinds = 0, wacht = 0;
bool bezig = false, aan = false, afremmen = false;

void spoelen(uint8_t bits) {
  digitalWrite(IN1, bits & 1);
  digitalWrite(IN2, bits & 2);
  digitalWrite(IN3, bits & 4);
  digitalWrite(IN4, bits & 8);
}

void motorAan() {
  spoelen(FASEN[positie & 7]);
  aan = true;
  stilSinds = millis();
}

void motorUit() {
  spoelen(0);
  aan = false;
}

float hoek(long stappen) { return nulpunt + stappen / in.stappen; }

void start(long naar) {
  doel = naar;
  if (doel == positie) return;
  float s = fabs(in.stappen), v = min(snelheid, in.maxSnelheid) / 60.0 * s;
  v2max = v * v;
  twee_a = 2.0 * in.versnelling * s;
  v2 = min(START2, v2max);
  if (!aan) {
    motorAan();
    delay(20);                                                // rotor laten uitlijnen
  }
  wacht = 1e6 / sqrt(v2);
  vorigeStap = micros();
  afremmen = false;
  bezig = true;
}

// Rustig stoppen: het doel wordt het punt waar de motor kan stilstaan.
void stop() {
  if (!bezig) return;
  long rem = v2 > START2 ? (long)((v2 - START2) / twee_a) + 1 : 0;
  if (rem < labs(doel - positie)) doel = positie + (doel > positie ? rem : -rem);
  if (doel == positie) {
    bezig = false;
    stilSinds = millis();
  }
}

void motorTaak() {
  if (!bezig) {
    if (aan && in.uitNa && millis() - stilSinds >= in.uitNa * 1000UL) motorUit();
    return;
  }
  if (micros() - vorigeStap < wacht) return;
  vorigeStap += wacht;
  positie += doel > positie ? 1 : -1;
  spoelen(FASEN[positie & 7]);
  long rest = labs(doel - positie);
  if (rest == 0) {
    bezig = false;
    stilSinds = millis();
    return;
  }
  // zo snel als mag, maar altijd langzaam genoeg om voor het doel tot de startsnelheid af te remmen
  float rem = START2 + twee_a * (rest - 1);
  v2 = min(min(v2 + twee_a, v2max), max(rem, min(START2, v2max)));
  wacht = 1e6 / sqrt(v2);
}

// ---------------------------------------------------------------- G-codes
char regel[64];
uint8_t lengte = 0;
bool teLang = false, regelKlaar = false;
bool okLater = false;                                         // "ok" volgt als de beweging of pauze klaar is
unsigned long pauzeVanaf = 0, pauzeDuur = 0;
bool afgebroken = false;

// Zoekt een letter met getal, zoals A90 of F300. Een letter zonder getal telt niet mee.
bool waarde(char letter, float &w) {
  for (char *p = regel; *p; p++)
    if (*p == letter) {
      char *eind;
      w = strtod(p + 1, &eind);
      return eind != p + 1;
    }
  return false;
}

void fout(const __FlashStringHelper *tekst) {
  Serial.print(F("error: "));
  Serial.println(tekst);
}

void toonPositie() {
  Serial.print(F("A:"));
  Serial.print(hoek(positie), 3);
  Serial.print(F(" doel:"));
  Serial.print(hoek(doel), 3);
  Serial.print(F(" stappen:"));
  Serial.print(positie);
  Serial.println(bezig ? F(" draait") : F(" stil"));
}

void toonInstellingen() {
  Serial.print(F("M92 A"));
  Serial.println(in.stappen, 4);
  Serial.print(F("M203 A"));
  Serial.println(in.maxSnelheid, 1);
  Serial.print(F("M201 A"));
  Serial.println(in.versnelling, 2);
  Serial.print(F("M84 S"));
  Serial.println(in.uitNa);
}

// Zet het nulpunt zo dat de huidige stand h graden heet, zonder te bewegen.
void noem(float h) {
  positie &= 7;                                               // de fase van de spoelen blijft gelijk
  doel = positie;
  nulpunt = h - positie / in.stappen;
}

bool as(float &w) { return waarde('A', w) || waarde('X', w); }

void voerUit() {
  float w, f;
  char soort = regel[0];
  float getal = -1;
  if ((soort != 'G' && soort != 'M') || !waarde(soort, getal) || getal < 0 || getal != (int)getal)
    return fout(F("onbekende opdracht"));
  int code = getal;

  if (soort == 'G') switch (code) {
    case 0:
    case 1:
      if (waarde('F', f)) {
        if (!(f > 0)) return fout(F("F moet groter dan 0 zijn"));
        snelheid = f;
      }
      if (as(w)) {
        float h = relatief ? hoek(doel) + w : w;
        float n = (h - nulpunt) * in.stappen;
        if (!(fabs(n) < 1e9)) return fout(F("hoek te groot"));
        start(lround(n));
        okLater = true;
        return;
      }
      break;
    case 4:                                                   // P milliseconden of S seconden
      if (waarde('S', w)) w *= 1000;
      else if (!waarde('P', w)) w = 0;
      if (!(w >= 0 && w < 4e9)) return fout(F("ongeldige pauze"));
      pauzeVanaf = millis();
      pauzeDuur = w;
      okLater = true;
      return;
    case 28:                                                  // geen eindschakelaar: terug naar 0
      start(lround(-nulpunt * in.stappen));
      okLater = true;
      return;
    case 90: relatief = false; break;
    case 91: relatief = true; break;
    case 92: noem(as(w) ? w : 0); break;
    default: return fout(F("onbekende G-code"));
  }
  else switch (code) {
    case 17: motorAan(); break;
    case 18:
    case 84:
      if (waarde('S', w)) {
        if (!(w >= 0 && w <= 65535)) return fout(F("S moet 0 tot 65535 zijn"));
        in.uitNa = w;
      } else motorUit();
      break;
    case 92:
      if (as(w)) {
        if (!(fabs(w) >= 1 && fabs(w) <= 10000)) return fout(F("stappen per graad: 1 tot 10000"));
        float h = hoek(positie);
        in.stappen = w;
        noem(h);
      } else toonInstellingen();
      break;
    case 201:
    case 203:
      if (!as(w) || !(w > 0)) return fout(F("A groter dan 0 nodig"));
      (code == 201 ? in.versnelling : in.maxSnelheid) = w;
      break;
    case 114: toonPositie(); break;
    case 115: Serial.println(F("FIRMWARE_NAME:Draaiplateau 1.0 AXIS:A (graden)")); break;
    case 112: break;                                          // bij stilstand niets te stoppen
    case 400: break;                                          // "ok" komt toch al pas na de beweging
    case 500: EEPROM.put(0, in); break;
    case 501:
    case 502: {
      float h = hoek(positie);
      Instellingen e;
      EEPROM.get(0, e);
      in = code == 501 && e.merk == MERK ? e : STANDAARD;
      noem(h);
      break;
    }
    case 503: toonInstellingen(); break;
    default: return fout(F("onbekende M-code"));
  }
  Serial.println(F("ok"));
}

// Haalt commentaar, spaties, regelnummers en controlegetallen weg. Geeft false bij een lege regel.
bool maakSchoon() {
  uint8_t n = 0;
  bool haakje = false;
  for (uint8_t i = 0; i < lengte; i++) {
    char c = toupper(regel[i]);
    if (c == ';' || c == '*') break;
    if (c == '(') haakje = true;
    else if (c == ')') haakje = false;
    else if (!haakje && c > ' ') regel[n++] = c;
  }
  regel[n] = 0;
  if (regel[0] == 'N') {
    char *p = regel + 1;
    while (isdigit(*p)) p++;
    memmove(regel, p, strlen(p) + 1);
  }
  return regel[0];
}

void leesSerieel() {
  while (Serial.available()) {
    char c = Serial.peek();
    // deze twee werken direct, ook tijdens het draaien
    if (c == '!' || c == '?') {
      Serial.read();
      if (c == '?') toonPositie();
      else {
        if (okLater) afgebroken = true;
        pauzeDuur = 0;
        stop();
      }
      continue;
    }
    if (regelKlaar) return;                                   // eerst de vorige regel afmaken
    Serial.read();
    if (c == '\n' || c == '\r') {
      if (teLang) fout(F("regel te lang"));
      else if (lengte) {
        if (maakSchoon()) regelKlaar = true;
        else Serial.println(F("ok"));
      }
      lengte = 0;
      teLang = false;
    } else if (lengte < sizeof regel - 1) regel[lengte++] = c;
    else teLang = true;
  }
}

void setup() {
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);
  motorUit();
  EEPROM.get(0, in);
  if (in.merk != MERK) in = STANDAARD;
  Serial.begin(115200);
  Serial.println(F("Draaiplateau 1.0 klaar"));
}

void loop() {
  motorTaak();
  leesSerieel();
  if (okLater && !bezig && millis() - pauzeVanaf >= pauzeDuur) {
    okLater = false;
    pauzeDuur = 0;
    if (afgebroken) fout(F("afgebroken"));
    else Serial.println(F("ok"));
    afgebroken = false;
  }
  if (!regelKlaar) return;
  if (okLater) {
    if (strcmp(regel, "M112")) return;                        // alleen M112 gaat voor
    regelKlaar = false;
    afgebroken = true;
    pauzeDuur = 0;
    stop();
    return;
  }
  regelKlaar = false;
  voerUit();
}
