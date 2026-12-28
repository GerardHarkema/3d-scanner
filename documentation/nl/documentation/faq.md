# Veelgestelde vragen (FAQ)

## De camera

**De app vindt geen camera.**
Controleer de kabel, stel op Linux de [udev-regel](installatie.md) in en sluit andere programma's die de camera gebruiken.

**De app meldt USB 2.**
Gebruik een USB 3-kabel in een USB 3-poort. Op USB 2 komen de grote beelden trager binnen.

**De app blijft *Onscherp* melden.**
Zet de camera op 30 tot 35 cm, zorg voor meer zacht licht en begin opnieuw. De camera stelt dan opnieuw scherp.

## Het model

**Er zitten gaten of verticale strepen in het model.**
Daar is geen oppervlak gemeten. Maak kleinere stappen (2 cm aan de rand), maak alle drie de rondes compleet en
voorkom overbelichting. Zie [de ideale opstelling](opstelling.md).

**De maten kloppen niet.**
[Kalibreer de mat](#mat-kalibreren) en reken de scan opnieuw uit met
*Huidige kalibratie van de mat gebruiken*.

**De app meldt dat de mat niet vlak ligt.**
Het papier bobbelt. De software verrekent dat, maar plak de mat voor een beter resultaat opnieuw, over het hele
oppervlak.

**Er zit een stuk van de mat aan het object vast.**
Verhoog bij **Opnieuw berekenen** de waarde bij *Onderkant wegsnijden*.

**De onderkant is vlak.**
Dat klopt. De camera ziet de onderkant niet, dus die wordt vlak dichtgemaakt.

## Windows

**Werkt de scanner op Windows?**
De software en alle pakketten zijn er geschikt voor, maar hij is alleen op Linux getest. Begin na
[het installeren](installatie.md) daarom met de cameratest.

**De scan mislukt of er worden geen beelden bewaard.**
Gebruik geen accenten of andere bijzondere tekens in de map van de scanner en in de naam van een scan.

**Python meldt *DLL load failed*.**
Installeer de nieuwste [Visual C++ Redistributable (X64)](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)
van Microsoft en start de computer opnieuw op.

## Overig

**Waar staan mijn scans?**
In de map `workspace`, elk in een eigen map die met `scan_` begint. Verwijderde scans staan in `.prullenbak`.

**Kan ik een andere camera gebruiken, zoals een RealSense?**
Nu niet. De aansturing in `oakd.py` is gemaakt voor camera's van Luxonis.
