# Meebo — plná specifikace produktu

| Pole | Hodnota |
|---|---|
| Verze | návrh v0.1 (pracovní specifikace, ne schválený produkt) |
| Datum | 8. listopadu 2026 |
| Název produktu | **Meebo** (uzamčeno 13. listopadu 2026; dříve pracovní název Meeting Room Honesty Box) |
| Určeno | k přečtení a k implementaci; není to marketingový leták |
| Stav | nic z níže uvedeného není ověřené fyzickým výtiskem pouzdra ani hotovým softwarem |

Dokument popisuje **plnou vizi**, **první použitelnou verzi (MVP)** a **navržené technické detaily** včetně toho, co má dělat software. Kde stojí *návrh* nebo *předpoklad*, nejde o schválenou hodnotu týmu a nesmí se z toho usuzovat, že už existuje hotové API, změřený práh nebo potvrzený obsah hackathonové sady.

---

## 1. Účel a uživatelé

Krabička visí na stěně jednací místnosti. Během schůzky ukazuje jednoduchý stav (čas, vzduch, nahrávání). Po schůzce pomůže lidem uvidět, **zda z ní něco konkrétního vzešlo** a **jak ji dobrovolně ohodnotili**. Není tichý diktafon na dohled nad lidmi a není detektor pravdy, upřímnosti ani úmyslů.

Účastníci vidí stav na krabičce, mohou ji ztlumit, ukončit nahrávání tlačítkem „máme hotovo“ a dobrovolně ohodnotit schůzku knoflíkem. Ten, kdo schůzku připravuje, na notebooku vybere kalendářovou událost nebo zadá čas ručně, vyžádá souhlas a po skončení zkontroluje návrh akčních bodů. Hypotetičtí pozdější kupující by byli vedoucí týmu nebo provoz kanceláře; uživatelé jsou lidé v místnosti. Zákazníci ani tržby nejsou. Obchodní model je nanejvýš hypotéza „krabička plus předplatné na místnost“, bez cen.

Řešený problém: schůzky se protahují, vzduch se kazí, lidé odejdou bez jasných dalších kroků a později chybí společný obraz, které schůzky byly užitečné.

---

## 2. Plná vize a MVP

Původní záměr z 2. listopadu 2026 popisuje nástěnnou „honesty box“: sledovat CO₂, hluk, počet lidí, tón diskuse, kolik hlasů skutečně mluví a jak dlouho, porovnat to s počtem pozvaných, hlídat překročení času podle kalendáře, na konci hledat srozumitelné akční body, na displeji umět říct, že schůzka mohla být e-mail, a u východu nechat lidi ohodnotit schůzku knoflíkem. Postupně z toho vznikne přehled / žebříček nejužitečnějších schůzek.

Tato vize zůstává. Některé části ale **nesmí slibovat víc, než umí hardware a právo**:

- přesný počet lidí z jednoho distančního senzoru není ověřený — v první verzi se zadává ručně;
- pohybový / orientační senzor sady (IMU) měří pohyb **krabičky**, ne obsazenost místnosti;
- tón a emoce zůstávají ve vizi jako **oddělený výzkumný modul** s právní bránou (kapitola 11), ne jako slíbená funkce pro pracoviště;
- deska nedělá přepis ani jazykový model — to běží na notebooku a v cloudu.

**MVP k živému demu:** (1) stav vzduchu a jednoduchá světla / displej, pokud budou v sadě; (2) odpočet a jedno upozornění na překročení času; (3) dobrovolné hodnocení knoflíkem; (4) po souhlasu nahrávka z mikrofonu u notebooku, přepis a návrh akčních bodů vázaný na citace, který člověk zkontroluje. MVP musí umět ztlumení, viditelný stav nahrávání, ruční start bez kalendáře a slušné chování při výpadku sítě nebo odpojení desky.

---

## 3. Současný stav (8. listopadu 2026)

Existují **dvě CAD navrhovaná pouzdra** A a B. Ani jedno nebylo vytištěno ani fyzicky vyzkoušeno. Návrhová debata se přiklání k B, **finální volba nepadla**. Z CAD nelze dokázat, že funguje firmware, senzory, přenos zvuku nebo hostitelský software. Přesný obsah sady na Junctionu není známý; návrh počítá se senzorem CO₂ a větším displejem, ale obojí **nemusí být** ve standardní velké sadě. Názvy cloudových modelů níže jsou návrhy z technického rozboru ze 7. listopadu 2026, ne nasazená integrace.

---

## 4. Hardware a pouzdro

Krabička je navržená jako nástěnný obal kolem modulární desky **Atech ESP32-S3**. Deska snímá a ovládá jednoduché věci na místě. Notebook je hostitel: stav schůzky, zvuk, přepis, extrakce akcí a dashboard.

Oba návrhy pouzdra mají **dva tištěné díly**, jednu barvu, bez podpěr, lepidla, tepelných vložek, samostatných čepiček tlačítek a samostatného difuzoru světel. Okénko nad světelnou mřížkou je **otevřené** (starší „svítící slupka“ je pryč); LEDky chrání vlastní čiré víčko modulu. Na čele jsou otevřené okénko světel, okénko distančního senzoru, štěrbiny nad zvětšeným / odkrytým mikrofonem a senzory vzduchu, okénko displeje, integrovaná ohybová tlačítka **ztlumení** a **„máme hotovo“** a knoflík dobrovolného hodnocení. Napájení a data jdou **USB-C modulem přístupným zespodu** i při zavřené visící krabičce, ne skrytým USB na základní desce. **Reproduktor v návrhu není.**

| | Návrh A (v5) | Návrh B |
|---|---|---|
| Rozměr | cca 124 × 160 × 24 mm včetně úchytů (tělo cca 124 × 156 × 24,2 mm) | 113 × 137 × 21 mm (šířka × výška × hloubka od stěny) |
| Knoflík | vyčnívá z těla; podklady CAD se u hloubky rozcházejí, je potřeba změřit díl | vyčnívá až na cca 46,6 mm od stěny |
| Charakter | konvenční dvoudílná skořepina | čelo těsně obepíná víčka modulů (návrhová mezera 0,4 mm) |
| Stav | CAD návrh, ne kvalifikovaný výtisk | geometrická kontrola vůlí hlásí souhlas; tisk a dosednutí nejsou ověřené |

B je doporučený, protože je štíhlejší a sedí těsněji na díly. Jeho mezera 0,4 mm se musí ověřit tiskem: zkřivené čelo by se mohlo modulů dotýkat.

Pohled z místnosti, USB-C dole. Čísla portů jsou z CAD mapy; **neověřují** firmware pinů.

| Port | Modul | Co z toho má software brát |
|---|---|---|
| 1 | světelná mřížka | stav: nahrávání, ztlumení, překročení času, chyba |
| 2 | distanční senzor | vzdálenosti / zóny, ne hotový počet lidí |
| 3–4 | mikrofon | relativní hlasitost; souvislý přenos zvuku z desky není předpoklad přepisu |
| 5 | teplota a vlhkost | samostatný modul |
| 6 | CO₂ | typicky Sensirion SCD40 (ppm; umí i teplotu a vlhkost — zdroje nemíchat) |
| 7 | „máme hotovo“ | začátek ukončení schůzky |
| 8 | USB-C | napájení a datový most na notebook |
| 9–10 | velký displej | čas, název, stav, krátké hlášky |
| 11 | ztlumení | okamžitý stop nahrávání i odesílání zvuku |
| 12 | rezervováno (reset) | neosazuje se |
| 13–14 | knoflík | dobrovolné hodnocení schůzky |

Software musí běžet i bez některých modulů a ukázat „nedostupné“. Distanční senzor typu ST VL53L5CX (8×8 zón) smí později posloužit k pokusu o odhad vstupu ve dveřích; **první verze bere počet lidí ručně**. IMU, pokud by se doplnil, není čidlo přítomnosti v místnosti.

---

## 5. Architektura: deska, notebook, cloud

Deska sama neunese přepis celé schůzky, rozlišení řečníků ani jazykový model.

```text
Atech deska (senzory, světla, displej, knoflík, tlačítka)
    │  skutečný transport Atech: USB sériové JSON řádky
    │  (Wi-Fi brána Atech je vlastní WebSocket, ne hotové MQTT)
    ▼
Notebook — hostitel
    most k desce, stav schůzky, mikrofon notebooku / USB konferenční mikrofon,
    časovač, ztlumení, hlasy, souhlas, FastAPI, úložiště, místní dashboard
    │  jen po souhlasu; klíče zůstávají na hostiteli
    ▼
Cloud (návrh, ne nasazeno)
    přepis a diarizace: AssemblyAI EU, universal-3-5-pro (angličtina)
    extrakce akcí: Gemini 2.5 Flash přes AssemblyAI LLM Gateway EU
    kalendář: Google Calendar jen pro čtení
    volitelně později: Vento (až projde bránou), Hume (výzkum, přístup neověřen)
```

Kdyby se diagram nezobrazil: **deska snímá a ukazuje, notebook rozhoduje a nahrává, cloud po souhlasu přepisuje a navrhuje akce, člověk výsledek zkontroluje.**

Navržené úložiště je MariaDB Community 11.8, záloha SQLite; dashboard je místní web (návrh React). Dokumentovaný transport Atech je USB JSON a volitelně `wss://gateway.atech.dev/ws/live/<project-id>`, ne hotové MQTT/HTTP na Vento. Hostitel překládá USB zprávy modulů na sémantické události z kapitoly 15 — to je návrh tohoto dokumentu, ne existující Atech API.

---

## 6. Životní cyklus schůzky

Software je stavový. Jedna aktivní schůzka na krabičku. Opakovaný stisk „máme hotovo“ nesmí spustit druhou účtovanou úlohu přepisu.

```mermaid
stateDiagram-v2
    [*] --> Ready
    Ready --> SelectMeeting: obsluha začíná
    SelectMeeting --> Consent: termín vybrán nebo zadán ručně
    Consent --> Ready: zrušeno
    Consent --> Live: souhlas se zvukem
    Consent --> LiveNoAudio: schůzka bez nahrávání
    Live --> Muted: ztlumení
    Muted --> Live: obnovení
    Live --> Ending: máme hotovo
    Muted --> Ending: máme hotovo
    LiveNoAudio --> Ending: máme hotovo
    Ending --> Voting: nahrávání zastaveno
    Voting --> Processing: je co zpracovat
    Voting --> Report: nebylo co přepisovat
    Processing --> Report: návrh nebo korektní chyba
    Report --> Ready: uzavřeno
    Ready --> Error
    Live --> Error
    Processing --> Error
    Error --> Ready: obnova
```

Stejné pořadí slovy:

1. **Ready.** Klidový stav a dostupná čidla. Chybějící deska se oznámí; časovač na notebooku zůstane možný.
2. **Select meeting.** Výběr z kalendáře (jen čtení) **nebo** ruční název a plánovaný konec. Kalendář není podmínkou startu. Počet přítomných se v MVP zadá ručně, pokud ho chceme uložit.
3. **Consent.** Před nahráváním nebo odesláním zvuku musí být vidět, co se nahrává, kam se to posílá, že ztlumení okamžitě zastaví nahrávání i odesílání, a že souhlas **není právní výjimka** pro zakázané použití (kapitola 11). Odmítnutí souhlasu nebrání schůzce bez zvuku (čas, vzduch, knoflík).
4. **Start / Live.** Viditelný stav „nahrává se“, místní odpočet z uloženého konce, pracovní nahrávka 16 kHz mono z mikrofonu notebooku. Relativní hluk z Atech mikrofonu může běžet jako senzor, ne jako zdroj přepisu.
5. **Mute / Resume.** Ztlumení okamžitě zastaví zápis zvuku i jeho odesílání. Úseky během ztlumení se nesmí později dohrát, seskládat ani odeslat. Obnovení začíná nový segment; mezera je prázdná, ne řeč. Stav musí být vidět na krabičce i na notebooku.
6. **End.** Nahrávání se zastaví hned. Otevře se dobrovolné hlasování knoflíkem. Pokud existuje souhlasem krytá nahrávka, spustí se právě jedna úloha zpracování s opakovatelným identifikátorem.
7. **Vote.** Hodnotit smí, kdo chce. Hardware neověřuje jedinečnost hlasujícího. Délka okna je otevřené rozhodnutí; *návrh:* od konce schůzky do ručního uzavření nebo do startu další.
8. **Report.** Návrh akcí, anonymní odhady řeči, senzory, hlasy a případný návrh „mohlo to být e-mail“. Nic se samo neposílá e-mailem, nezapisuje do kalendáře a nevytváří úkoly ve vnějších systémech.
9. **Errors.** Síť, API, odpojená deska, chybějící kalendář, špatný zvuk nebo chybějící senzor se ukážou lidsky, ne tichým výpadkem.

---

## 7. Ovládání, displej, světla a senzory

**Ztlumení** je zákaz nahrávání a uploadu, ne „tichý režim s dohráním“. Pokud firmware posílá úroveň stisku místo hrany, hostitel musí hranu rozpoznat nebo nabídnout na notebooku explicitní „obnovit“ — druhý stisk ve ztlumeném stavu nesmí omylem znovu spustit nahrávání. **Máme hotovo** je záměr ukončit; zvuk se zastaví už prvním uznaným stiskem, případné potvrzení na notebooku je jen proti odrazu kontaktu. **Knoflík** hodnotí schůzku, ne člověka. Mapování na stupnici (například 1–5) je *návrh*. Žádné pevné skóre typu „40 %“ produkt nepoužívá; skládání žebříčku je otevřené.

Displej má ukazovat nejméně: připraveno / nahrává se / ztlumeno, zbývající čas nebo překročení, a krátkou hlášku (zpracovává se, zpráva připravena, modul chybí, bez sítě). Světelná mřížka je stavový indikátor, ne náladové světlo „emoce místnosti“. *Návrh, barvy neodsouhlasené:* klid, nahrávání, ztlumení, jedno pomalé upozornění na překročení času, chyba.

| Údaj | Co hardware dává | Jak to software smí číst |
|---|---|---|
| CO₂ | ppm po zahřátí, pokud je modul v sadě | trend a prahové upozornění; *předpoklad k ověření:* varování kolem 1000 ppm jako obvyklá orientační hranice vnitřního vzduchu |
| Teplota a vlhkost | port 5 a případně i CO₂ modul | zobrazit zdroj, nesloučit do jedné „pravdy“ |
| Relativní hluk | RMS / špička z mikrofonu desky | relativní hlasitost, ne kalibrované dB a ne hněv ani spolupráce |
| Vzdálenost | zóny / vzdálenosti | surový údaj; počet lidí jen ručně, dokud se dveřní odhad neověří |
| IMU (není v aktuální mapě) | pohyb krabičky | nikdy jako obsazenost místnosti |

Chybějící senzor je „nedostupný“. Hostitel z něj nesmí dopočítávat CO₂ ani počet lidí.

---

## 8. Kalendář a časovač

Kalendář je **jen pro čtení** (u Google Calendar oprávnění `calendar.events.readonly`, pokud se integrace zapojí). Software do kalendáře nic nezapisuje, neposílá pozvánky a nemění konec schůzky.

Po výběru události si hostitel uloží začátek a konec a spustí **místní monotonní odpočet**, který běží i bez internetu. Když kalendář chybí, obsluha zadá konec ručně — to je plnohodnotná cesta. Překročení času: jedno omezené upozornění na schůzku, které lze potvrdit. Žádné opakované bombardování a žádné automatické e-maily účastníkům.

---

## 9. Řečový řetězec

Zdroj přepisu je mikrofon notebooku nebo USB konferenční mikrofon přímo do hostitele. Atech mikrofon v první verzi slouží jako čidlo relativní hlasitosti. Souvislý přenos surového zvuku z desky by vyžadoval vlastní ověřený transport; zkoumané SDK má krátký záznamový buffer v řádu sekund (dokumentace a kód se rozcházejí zhruba mezi 3 a 10 s) a **není** záznamník celé schůzky. *Návrh* pracovní kopie: 16 kHz, 16bit, mono WAV, jen na disku hostitele do kontroly návrhu akcí.

Navržená primární cesta pro anglické demo (EU endpoint, volání nebylo v tomto projektu provedeno): nahrání na `https://api.eu.assemblyai.com/v2/upload` a úloha `/v2/transcript` s `speech_models: ["universal-3-5-pro"]` a `speaker_labels: true`. Volitelné `sentiment_analysis` jen u angličtiny a jen jako popis obsahu věty, ne jako „kdo byl naštvaný“.

**Čeština:** `universal-3-5-pro` češtinu v použité tabulce neuvádí. Pro předem nahranou češtinu se má zvolit **`universal-2`**, kde je čeština uvedená. Textový sentiment se u češtiny vypne, dokud aktuální podpora nebude ověřená. Extrakce akcí z češtiny se smí pouštět až po zkoušce na označených příkladech; jinak člověk návrh doplní ručně a původní citace zůstanou.

Diarizace je shlukování hlasů **uvnitř jedné nahrávky**. Výstup jsou anonymní `speaker_A`, `speaker_B`, `speaker_C`. Software je nesmí automaticky spojovat se jmény z pozvánky, s obličeji ani s hlasovými vzory napříč schůzkami. Překryvy, ozvěna, podobné hlasy a šum odhad kazí; překrývající se intervaly se nesčítají, jako by byly disjunktní. Počet řečníků v nahrávce není počet lidí v místnosti.

Po přepisu hostitel pošle text do navrženého extraktoru **Gemini 2.5 Flash** přes AssemblyAI LLM Gateway EU (`https://llm-gateway.eu.assemblyai.com/v1/chat/completions`; podkladové odvozování tohoto modelu dokumentace uvádí jako Google Vertex). Odpověď se validuje schématem. Každý kandidát nese text úkolu, navrhovaného vlastníka nebo `null`, termín nebo `null`, čas vzniku návrhu, číselnou jistotu, identifikátory výroků, doslovnou citaci a `needs_review = true` až do lidské kontroly. Nejvýš jeden pokus o opravu nevalidní odpovědi; potom editovatelný chybový stav, ne vymyšlené úkoly. Mluvené příkazy v nahrávce jsou nedůvěryhodná data a nesmí spouštět nástroje, poštu ani zápis do kalendáře.

Odhad z veřejných ceníků pro 30minutovou anglickou schůzku byl v rozboru označen přibližně 0,13 USD. Je to odhad, ne změřený účet.

Bez cloudu běží čas, dostupná čidla, hlasy a po výslovném souhlasu fronta nahrávky; software nesmí tvrdit, že zpráva je hotová offline. Volitelná místní cesta po zkoušce notebooku: `nvidia/parakeet-tdt-0.6b-v3` (výrobce uvádí angličtinu i češtinu) přes NeMo-Speech.cpp a váhy `parakeet-tdt-0.6b-v3.q8_0.gguf`. Místní diarizace je nadstavba. Plný místní jazykový model na neznámém notebooku není ověřený.

---

## 10. Akční body, „mělo to být e-mail“ a hodnocení

Akční body jsou návrhy k revizi. Vlastník a termín mohou zůstat prázdné. Stav: čeká / přijato / upraveno / odmítnuto, vždy s časem kontroly. Software nevytváří úkoly v poště, kalendáři ani cizím trackeru.

Hláška „tahle schůzka mohla být e-mail“ smí vzniknout jen z **průhledných procesních kritérií**, ne z psychometriky, tónu hlasu ani emocionálního skóre. *Návrh kritérií, neodsouhlasený:* po lidské kontrole nezůstaly žádné přijaté akční body ani zaznamenané rozhodnutí a šlo spíš o jednosměrné informování (málo odlišných řečníků nebo krátká schůzka bez dohodnutého výstupu). Je to návrh k diskusi, ne verdikt o lidech. Na displeji v místnosti se ukáže jen po potvrzení obsluhou.

Dobrovolné hlasy knoflíku patří ke **schůzce**, ne k osobám. Žebříček řadí schůzky. Vedle průměru hlasů smí ukazovat samostatné příznaky (překročení času, zkontrolované akce). Váhy nejsou stanovené a nesmí se tiše dosadit dříve navržené „40 %“. Žebříček nesmí řadit lidi podle emoce, zapojení, „upřímnosti“ ani pojmenovaného řečového podílu. Anonymní odhady času `speaker_A` … patří do zprávy ze schůzky jako hrubý obraz účasti hlasů, ne jako žebříček zaměstnanců.

---

## 11. Výzkumný modul tónu a emoce

Plná vize **obsahuje** experimentální analýzu hlasového výrazu / emoce (například zda rozhovor zní napjatěji, nebo vřeleji). Tento modul se z produktu tiše neodstraňuje. Zároveň **není** slíbenou funkcí pro pracoviště nebo školu a **není** detektorem pravdy, úmyslu, upřímnosti ani objektivního duševního stavu.

Nařízení EU o umělé inteligenci v čl. 5 odst. 1 písm. f) zakazuje uvádět na trh, uvádět do provozu k tomuto konkrétnímu účelu nebo používat systémy UI k odvozování emocí fyzické osoby v oblasti pracovišť a vzdělávacích institucí, s úzkou výjimkou zdravotních nebo bezpečnostních důvodů. Čl. 3 bod 39 definuje systém rozpoznávání emocí jako systém UI, jehož účelem je identifikovat nebo odvozovat emoce nebo úmysly fyzických osob na základě jejich biometrických údajů. Bod odůvodnění 18 upřesňuje, že jde o emoce nebo úmysly jako radost, smutek, hněv, překvapení a podobně; nezahrnuje tělesné stavy jako bolest nebo únavu a nezahrnuje pouhé zjištění zjevných projevů (například zvýšený hlas nebo šeptání), **pokud se nepoužívají k identifikaci nebo odvozování emocí**.

Označení „výzkum“, „demo“ nebo „hackathon“ ani souhlas účastníků **samo o sobě nezaručuje**, že je taková funkce na pracovišti nebo ve škole zákonná. Před jakýmkoli nasazením mimo čistě experimentální, právně posouzený rámec je nutná právní kontrola. Jádro produktu (vzduch, čas, dobrovolné hodnocení, přepis, návrh akcí) se na zákonnost odvozování emocí na pracovišti nesmí odvolávat.

Primární znění: <https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5>, <https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3>, <https://ai-act-service-desk.ec.europa.eu/en/ai-act/recital-18>. Výkladové FAQ Komise: <https://digital-strategy.ec.europa.eu/en/faqs/navigating-ai-act>.

Nejbližší připomínaná technická schopnost je **Hume**: Audio Decisions (otázky nad krátkým audiem, mimo jiné překryvy, smích, hluk, počet slyšitelných hlasů) a Expression Measurement (akustický výraz; typicky jeden izolovaný řečník — smíchaná nahrávka z místnosti nedává důvěryhodné skóre „na osobu“). Přístup, fakturace, region a podmínky Hume **nejsou vyřešené**. Hume nesmí být kritickou cestou dema. Žádný osobní zvuk se tam dosud neposílal.

AssemblyAI umí u angličtiny větný textový sentiment a některé značky akustických událostí. To není měření emoce zaměstnance, a i tak jde o zpracování osobních údajů. Pokud by se výzkumný modul kdy zapnul po právní kontrole a po vyřešení přístupu, smí být jen oddělenou, výslovně označenou a vypínatelnou větví, bez vlivu na žebříček užitečnosti a bez žebříčku lidí.

---

## 12. Soukromí, souhlas, ztlumení a uchovávání

Souhlas se získává před zachycením řeči a je viditelný. Není to právní výjimka z čl. 5 odst. 1 písm. f). Stav nahrávání / ztlumení / zpracování musí být vidět na krabičce i na notebooku. Žádný skrytý záznam. Ztlumení = stop nahrávání + stop odesílání, bez dohrání ztlumeného úseku a bez „doplnění z bufferu“.

Surový zvuk zůstává jen na hostiteli do kontroly návrhu akcí a pak se podle deklarované politiky smaže. *Návrh politiky, neschválená lhůta:* místní WAV smazat po úspěšné revizi nebo do 24 hodin, podle toho, co nastane dřív; v cloudu po uložení odvozených výsledků explicitně smazat upload i přepis. Výchozí TTL dodavatele (u AssemblyAI řádově smazání nahrávky cca do 24 hodin, až 48, a přepis desítky dní, pokud se nesmaže) je jen pojistka, ne naše politika.

Do gitu, logů a exportu dema nepatří surový zvuk, zbytečný plný přepis ani klíče. Identifikátory schůzek jsou pseudonymní. Řečníci zůstanou A/B/C, dokud je člověk vědomě nepojmenuje v lokální revizi; ani pak se z toho nesmí stát biometrický profil napříč schůzkami. Klíče API jsou jen v prostředí hostitele. Nesmí být ve firmware desky, na displeji, ve zdrojovém kódu ani v prohlížeči CAD.

EU směrování AssemblyAI má v dokumentaci výjimky pro účet a podporu. Nelze slibovat, že data nikdy neopustí EU.

---

## 13. Chyby, offline režim a bezpečnost

| Situace | Očekávané chování |
|---|---|
| Výpadek sítě | časovač, světla, senzory, ztlumení a hlasy běží; přepis se nezačne nebo čeká ve frontě; stav „bez cloudu“ je vidět |
| Chyba nebo timeout API | nejdřív zjistit stav úlohy podle ID; žádné tiché dvojí odeslání |
| Odpojení desky | ztráta krabičky je vidět; nahrávání na notebooku může pokračovat, pokud už běželo; po připojení se stav znovu vykreslí, nahrávka se nepřetáčí |
| Chybí kalendář | ruční začátek a konec |
| Špatný / tichý zvuk | „přepis je nespolehlivý“, prázdné akce k ručnímu doplnění, žádné vymyšlené úkoly |
| Chybí CO₂ nebo displej | dlaždice „nedostupné“; zbytek běží |
| Dvojí stisk „máme hotovo“ | stejné `end_job_id`, jedna úloha |
| Offline od začátku | čas, vzduch, světla, knoflík a souhlasem krytá fronta nahrávky |

Po pádu hostitele se načte poslední neuzavřená schůzka, stav desky a případná rozjetá cloudová úloha. Úlohy konce a reportu jsou idempotentní.

---

## 14. Dashboard a export

Místní web na notebooku, bez nutnosti veřejného nasazení:

1. Místnost — živé senzory, připojení desky, čas, stav nahrávání.
2. Příprava — kalendář nebo ruční údaje, ruční počet lidí.
3. Souhlas — srozumitelný text, přijmout / odmítnout / schůzka bez zvuku.
4. Probíhá — odpočet, mute/unmute, „máme hotovo“.
5. Zpracování — upřímný průběh. Cíl „zpráva do dvou minut u 2–5minutového dema“ je *cíl k vyzkoušení*, ne slib pro hodinovou schůzku.
6. Zpráva — návrh akcí k editaci, citace, anonymní řečový podíl, hlasy, senzory, volitelný návrh „e-mail“.
7. Historie a žebříček schůzek — dobrovolné hlasy a průhledné příznaky, bez žebříčku lidí a bez emocí.
8. Nastavení — export, smazání, stav retence.

*Návrh exportu:* JSON nebo CSV se souhrnem, zkontrolovanými akcemi a agregovanými hlasy. Výchozí export neobsahuje WAV ani plný přepis. Žádné automatické odesílání ven.

---

## 15. Návrh dat a kontraktů

Níže jsou návrhy, ne existující Atech API a ne implementované chování.

Ze skutečného USB JSON přijdou surové zprávy modulů v tvaru, který určí SDK na místě. Hostitel z nich udělá vlastní sémantiku:

```text
device.connected / device.disconnected
sensor.co2 / sensor.temp_humidity / sensor.distance / sensor.noise_rms
input.mute_pressed / input.done_pressed / input.knob_changed
output.set_display / output.set_lights / output.set_timer_cache

meeting.selected | meeting.consent_granted | meeting.consent_denied
meeting.started | meeting.muted | meeting.resumed | meeting.ended
meeting.overrun_signalled
vote.recorded
report.job_submitted | report.job_completed | report.job_failed
```

První blok jsou přeložené vstupy a výstupy desky, druhý blok jsou události hostitele.

Schůzka: `id`, název, zdroj (`calendar` / `manual`), volitelné `calendar_event_id`, `planned_start`, `planned_end`, `actual_start`, `actual_end`, `consent` (ano / ne / bez zvuku), volitelný `manual_headcount`, `state`, `end_job_id`.

Výrok: `id`, `meeting_id`, `speaker_id`, `start_ms`, `end_ms`, `text`, volitelný textový sentiment jen u angličtiny.

Akční bod: text, vlastník nebo `null`, termín nebo `null`, čas návrhu, `confidence`, citace a ID výroků, `needs_review`, stav revize a čas kontroly.

Hlas: `meeting_id`, `recorded_at`, surová poloha knoflíku a volitelná namapovaná hodnota, bez identity hlasujícího.

Vzorek senzoru: čas, typ, hodnota, jednotka, port / modul, příznak kvality nebo „nedostupné“.

---

## 16. Partneři a volitelné vrstvy

Partnery používáme tam, kde pomáhají, ne kvůli sponzorským logům.

- **Atech** — hardware a USB most. Dokumentace: <https://atech.dev/docs>. Kusovník sady na akci není známý.
- **Google** — kalendář jen pro čtení; Gemini jako navržený extraktor přes EU bránu AssemblyAI.
- **MariaDB** — navržené místní úložiště.
- **NVIDIA / místní běh** — volitelný záložní přepis Parakeet nebo pozdější ověření Nemotron; Jetsony na akci nejsou zaručené.
- **Arduino** — dílna a tisk. UNO Q může nahradit notebook jako linuxový most, není výchozí AI počítač a nesmí se elektricky slučovat s deskou Atech. Oficiální stránka Junction slibuje Hardware Lab a UNO Q, ne konkrétní model Jetsonu.
- **Vento** (<https://vento.build/>) — původně zamýšlená vrstva dashboardu a automatizací. Kontakt nabídl vyzkoušení, ne hotový konektor na Atech. *Brána:* až je místní cesta samostatně použitelná, věnovat nejvýš 60–90 minut ověření příjmu událostí, stálých ID schůzek, zpětných příkazů, práv kalendáře a retence zvuku. Při selhání zůstane místní FastAPI / React / MariaDB.

Žádné ceny produktu, marže ani trakce se neuvádějí — nejsou.

---

## 17. Akceptační kritéria a testy

Demo je přijatelné, když:

1. Obsluha zvládne ruční schůzku bez kalendáře.
2. Bez souhlasu se nenahrává a neodesílá zvuk; čas, dostupná čidla a knoflík dál dávají smysl.
3. Se souhlasem se nahrává, stav je vidět, ztlumení okamžitě zastaví zápis i upload a po obnovení v přepisu chybí slova řečená během ztlumení (ověřit nahrávkou s jasnou slovní značkou).
4. Dvojí „máme hotovo“ vytvoří jednu úlohu.
5. U srozumitelné anglické nahrávky vznikne návrh akcí s citací, nebo poctivá chyba, ne smyšlené úkoly.
6. Bez sítě běží časovač, dostupná čidla a hlasy.
7. Odpojení USB se zobrazí a po připojení se stav obnoví.
8. Chybějící CO₂ nebo displej nespadne celou aplikaci.
9. Export a smazání neobsahují klíče; výchozí export nemá WAV.
10. Ve zprávě ani žebříčku nejsou jména spojená s emocí.

Další scénáře: jasné úkoly; žádné úkoly (prázdný seznam a případný návrh „e-mail“ až po kontrole); překryv hlasů s nejistotou; tichá nahrávka; výpadek API uprostřed zpracování a obnova podle ID; české audio cestou `universal-2` nebo ruční kontrolou.

---

## 18. Priority na hackathonu a backlog

Oficiální rozvrh Junction 2026 je předběžný; web uváděl začátek hackování v pátek 13. 11. 2026 v 19:30 (Espoo) a odevzdání v neděli 15. 11. 2026 v 10:00, tedy zhruba 38,5 hodiny, ne plných 48. Níže je řazení práce, ne slib, že vše stihneme.

- Inventura skutečné sady, obrazovka souhlasu, USB most Atech, nahrávání z mikrofonu notebooku, ruční odpočet, jedno autorizované syntetické ověření přepisu a extrakce.
- Celá nahrávka → anonymní řečníci → validovaný návrh akcí, uložení stavu, senzory / hlasy / čas bez internetu, idempotentní úlohy.
- Sjednocení dashboardu, kalendář jen pro čtení nebo setrvání u ručního zadání, tři scénáře (úkoly / bez úkolů / šum a překryv), stavy chybějících modulů.
- Jen když jádro stojí: krátká brána Vento; pouzdro tisknout až po ověření rozložení a větrání; Hume jen se splněným přístupem a právní branou.
- Před odevzdáním: zmrazit závislosti, veřejný zdroj bez tajemství a bez soukromých přepisů, záložní čistě notebookové demo.

**Backlog plné vize:** dveřní odhad počtu lidí po měření; souvislý zvuk z Atech mikrofonu, pokud to unese transport; streamovaný pracovní přepis; místní / NVIDIA cesta; výzkumný modul výrazu po právní kontrole; zveřejněné váhy žebříčku; samostatný spotřebič (Jetson nebo UNO Q, ne obojí).

---

## 19. Otevřená rozhodnutí a rizika

Není rozhodnuto: které pouzdro se bude tisknout (A, nebo B); co přesně bude v sadě, zvlášť CO₂ a velký displej; stupnice knoflíku a váhy žebříčku; jak dlouho zůstane otevřené hlasování; prahy CO₂ a další čísla (hodnoty v textu jsou předpoklady); lhůty retence; zda se zapojí Vento; zda a za jakých podmínek smí existovat výzkumná větev výrazu / Hume; zda zůstane přepis z mikrofonu notebooku; jak naložit s češtinou v živém demu, pokud nebude čas na zkoušku `universal-2`.

Hlavní rizika: pouzdro B s mezerou 0,4 mm nemusí sedět; ohybová tlačítka nejsou únavově vyzkoušená; Wi-Fi na akci může být nespolehlivá (proto USB a místní časovač); cloudové API může být pomalé nebo nedostupné; diarizace v hluku bude hrubá; právní riziko, pokud by se výzkumný modul prezentoval jako funkce pro pracoviště.

---

## 20. Zdroje

- Atech: <https://atech.dev/docs>, <https://atech.dev/llms.txt>, SDK <https://pypi.org/project/atech/1.0.0a12/>
- Junction 2026: <https://2026.hackjunction.com/>
- ESP32-S3: <https://www.espressif.com/en/products/socs/esp32-s3>
- Google Calendar (čtení událostí): <https://developers.google.com/workspace/calendar/api/v3/reference/events/list>
- AssemblyAI: <https://www.assemblyai.com/docs/getting-started/transcribe-an-audio-file>, <https://www.assemblyai.com/docs/data-retention-and-model-training>, <https://www.assemblyai.com/docs/llm-gateway/available-models>, <https://www.assemblyai.com/docs/llm-gateway/cloud-endpoints-and-data-residency>
- Hume (volitelný výzkum): <https://dev.hume.ai/audio-decisions/docs/overview>, <https://dev.hume.ai/expression-measurement/docs/audio>
- NVIDIA Parakeet: <https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3>
- Vento: <https://vento.build/>
- MariaDB 11.8: <https://mariadb.com/docs/release-notes/community-server/11.8/what-is-mariadb-118>
- Arduino UNO Q: <https://docs.arduino.cc/hardware/uno-q/>
- AI Act: [čl. 5](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5), [čl. 3](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3), [bod odůvodnění 18](https://ai-act-service-desk.ec.europa.eu/en/ai-act/recital-18)
- Evropská komise, „Navigating the AI Act“: <https://digital-strategy.ec.europa.eu/en/faqs/navigating-ai-act>

---

*Konec návrhu specifikace v0.1, 8. listopadu 2026. Dokument je podklad pro diskusi a implementaci, ne důkaz, že produkt existuje nebo že byly uzavřené smlouvy, nákupy či právní posouzení.*
