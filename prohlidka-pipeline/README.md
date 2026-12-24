# Pipeline pro FD 3D prohlídky

Z adresy, půdorysu a fotek z inzerátu udělá podklady pro 3D prohlídku v našem enginu
(build ze složky `prohlidky/horsovska`): `tour.json`, pozemek a okolí z katastru, slunce podle
skutečné polohy domu, výhled z oken, mapu lokality a AI fotky místností, které v prohlídce sedí
přesně na 3D pohled.

Data konkrétních nemovitostí (adresy, fotky, kontakty) do tohohle repozitáře nepatří,
repozitář je veřejný. Drž je ve vlastní složce zakázky mimo repo.

## Co je potřeba

```
pip install shapely numpy pillow
npm install            # v téhle složce: playwright + three
npx playwright install chromium
```

Žádná speciální GPU není potřeba. Rendery dělá Chromium bez okna; na Macu jede přes Metal
(pár sekund na snímek), v cloudu bez grafiky softwarově (asi minuta na snímek).

## Postup

1. **Katastr a mapy**

   ```
   python3 katastr.py --ulice "Název ulice" --cislo 17 --out zakazka/podklady
   ```

   Stáhne z RÚIAN (ČÚZK) adresní bod, obrys budovy, parcely, sousední budovy a osy ulic,
   ortofoto 120 × 120 m a mapu ZTM10. Vypíše výměru pozemku, délky hran a obrys domu
   v rámci domu (u na východ podél fasády, v na sever, počátek v JZ rohu). Podle obrysu
   zkalibruj půdorys: rozměry z výkresu musí sedět na obrys z katastru.

   Do `site.json` k tomu spočítá:
   - `location` a `northDeg`: zeměpisnou polohu a azimut horního okraje plánu od skutečného severu,
   - `terrain`: výšky terénu do 190 m od domu (DMR 5G) vztažené k podlaze přízemí,
   - `neighbors[].casti`: hmoty sousedních domů s výškou okapu, sklonem a směrem hřebene (DMP),
   - `trees`: stromy s výškou a šířkou koruny (povrch minus terén, mimo budovy).

   Podlaha přízemí je odhad 20 cm nad terénem u domu. Když projekt uvádí ±0,000 v m n. m.,
   zadej ji přes `--podlaha 338.42`.

2. **tour.json**

   Napiš skript zakázky podle `priklad_dum.py` s pomocí `tour_lib.py`: stěny s okny a dveřmi,
   místnosti, schody, střecha, nábytek, pozice fotek (`shot`), televize (`tv`), hotspoty,
   listing a branding. Engine si `tour.json` při načtení sám zkontroluje a chyby vypíše česky
   přímo v prohlídce, takže stačí prohlídku otevřít.

   Na co si dát pozor:
   - První stupeň schodiště musí mít volný nástup na straně, odkud se přichází
     (engine bere jako nástup hranu odvrácenou od druhého stupně). Stupeň aspoň 25 cm hluboký.
   - Skříně, obrazy a zrcadla nedávej na stěnu přes dveře (`offset` dveří je střed otvoru).
   - Přízemní dům je bez `levels` a bez klíče `level` (knihovna to řeší sama).
   - Vchod dej jako `t.vstup(...)`, vypínače přes `t.vypinac(...)`. Bez vypínače se v místnosti
     nedá večer rozsvítit.

3. **Okolí domu a slunce**

   ```python
   vnejsek = t.okoli("podklady/site.json", orto="podklady/orto.jpg", vjezd=[(4, 13.5)])
   tour = t.build(..., site="podklady/site.json", vnejsek=vnejsek,
                  slunce={"date": "today", "time": "14:00", "weather": "clear"})
   ```

   `okoli()` postaví terén, ulice, plot po hranici pozemku (s mezerami v místech `vjezd`), sousedy
   a stromy; střechy z `gable_roof()` dostanou krytinu a okapy. Je to výchozí stav: dlažby, barvy
   fasády, živé ploty a další detaily doplň podle fotek (`grounds`, `facade`, `hedges`, `plants`).

   S polohou a severem se v prohlídce samo objeví tlačítko Slunce (klávesa J):
   - **Čas**: datum, hodina, počasí a přehrání celého dne,
   - **Místnosti**: ke každému oknu světová strana a kdy jím jde přímé slunce,
   - **Místo**: klikneš na podlahu, zahradu nebo stěnu a vidíš, od kdy do kdy tam svítí,
   - **Rok**: jak se osvětlení mění po měsících.

   Vypočtené hodiny počítají se stínem domu, sousedů a plotů. Stromy vrhají stín jen v obraze,
   do hodin se nepočítají. Odkaz na konkrétní chvíli je
   `index.html#slunce=2026-06-21T20:15`, případně s počasím `,polojasno` nebo `,zatazeno`.

   Sever zadávej vždycky skutečný. Kladový sever katastrální mapy (S-JTSK) se od něj v Česku liší
   o 5 až 10°, slunce by pak chodilo o půl hodiny jinak. `katastr.py` to přepočítá sám; ručně
   (`north_deg=`) jen když adresa v katastru není.

4. **Výhled z oken** (byt ve vyšším patře nebo dům bez `okoli()`)

   ```
   python3 zem_ortofoto.py zakazka/podklady/site.json zakazka/podklady/orto.jpg prohlidka/tours/demo/vyhled/vyhled-zem.jpg --stred X Z --X0 10 --Z0 20
   node vyhled_panorama.js --site zakazka/podklady/site.json --orto zakazka/podklady/orto.jpg --out prohlidka/tours/demo/vyhled/vyhled-valec.jpg --stred X Z --X0 10 --Z0 20
   ```

   `X Z` je střed domu v souřadnicích enginu. Oba skripty vypíšou kousky pro `vyhled.json`
   (`ground.rect`, `cylinder`). Do `tour.json` pak `"backdrop": {"url": "vyhled/vyhled.json"}`
   a `"surroundings": "none"`, aby se nemíchaly vymyšlené vily se skutečným okolím.

5. **Rendery pozic fotek**

   Spusť prohlídku lokálně (`python3 -m http.server 8766` ve složce prohlídky) a:

   ```
   node render_pozice.js --url http://localhost:8766/index.html --out zakazka/rendery
   ```

   Skript otevře prohlídku s `?debug=1`, kamerou skočí přes `window.__tour.setPose(...)` přesně
   na místo každé fotky z `tour.json` (pozice, směr, zorný úhel) a uloží snímek. Značky a UI
   v renderu nejsou. Když kamera skončí ve zdi nebo ve skříni, uprav pozici v `shot(...)`.
   Dveře nastaví podle `doors` u fotky a v místnosti se zrcadlem počká, až se v něm objeví odraz.
   Hezké světlo si vybereš přes `--slunce 2026-06-21T16:00`.

6. **AI fotky**

   ```
   python3 ai_prompty.py prohlidka/tours/demo/tour.json styly.json zakazka/rendery zakazka/ai_vystup > zakazka/ai_zadani.json
   ```

   Pro každou fotku vznikne zadání: render (kompozice), předloha (materiály) a prompt. Generuje se
   v Higgsfieldu modelem Nano Banana 2 (2k, 3:2), 2 kredity za fotku, například přes Clauda
   s konektorem Higgsfield. Výsledky ulož jako `foto-01.png` …

   Fotky se dělají ve dvou vlnách:
   - **Vlna 1** je první fotka každé místnosti. Předlohou je skutečná fotka z inzerátu, když je.
   - **Vlna 2** jsou další fotky téže místnosti. Předlohou je hotová fotka z vlny 1, jinak by
     každá ukazovala jinou postel, podlahu nebo kuchyň.

   Po každé vlně porovnej fotky s rendery vedle sebe:

   ```
   python3 porovnej.py zakazka/rendery zakazka/ai_vystup zakazka/porovnani.jpg
   ```

   AI nejčastěji změní barvu rámů oken (hlavně střešních), podlahu v místnosti za dveřmi, nábytek
   v zrcadle nebo roční dobu za oknem. Přidá i věc, která je v promptu, ale na renderu není.
   Takovou fotku pusť znovu s přesnějším `zaber` ve `styly.json`.

   ```
   python3 vloz_fotky.py zakazka/ai_vystup prohlidka/tours/demo
   ```

   Fotky se zmenší, vloží do `fotky/` a popisky dostanou „AI vizualizace podle 3D modelu“.
   Popisky pak projdi ještě jednou proti hotové fotce, ať neslibují okno, které na ní není.

7. **Televize, informace, půdorys, mapa**

   Televize (`tv(...)`) pouští kanál z fotek místností, galerie (`listing.gallery`, sem patří
   skutečné fotky z inzerátu s `"kind": "photo"`), informací z `listing`, půdorysů
   (`floorPlan`) a mapy lokality (`listing.location.map`, z `katastr.py` je `mapa.jpg`).

## Soubory

| soubor | co dělá |
| --- | --- |
| `katastr.py` | adresa → parcely, budovy, ulice, poloha a sever, terén, sousedé, stromy, ortofoto, mapa ZTM10 |
| `tour_lib.py` | stavba `tour.json` v rámci domu (stěny, otvory, místnosti, schody, střecha, okolí, slunce, fotky) |
| `priklad_dum.py` | ukázkový dům, ověřený v enginu; se `site.json` i na skutečné adrese |
| `zem_ortofoto.py` | ortofoto do souřadnic enginu (zem výhledu) |
| `vyhled_panorama.js` | panorama okolí z katastru (válec výhledu) |
| `render_pozice.js` | rendery z enginu na pozicích fotek (podklad pro AI) |
| `ai_prompty.py` | zadání AI fotek pro každou pozici, ve dvou vlnách |
| `porovnej.py` | kontrolní list: render a AI fotka vedle sebe |
| `vloz_fotky.py` | vložení hotových AI fotek do prohlídky |
| `stromy_glb.py` | low-poly stromy a keře (.glb) pro zeleň podél plotů podle ortofota |

## Na co si dát pozor v enginu (ověřeno na Horšovské)

- Modely `.glb` (stromy) engine načítá jen z `apartment.furnishing.items`, ne z `furniture`. Vrstvu zapne `?zarizeni=1` nebo localStorage v `index.html`.
- Strop místnosti nemůže být výš než `wallHeight` podlaží a podlaží nesmí zasahovat do dalšího podlaží. Klenutý strop přístavby nad touto výškou nechá díru: zakryje ji rovný podhled (`panel` s `variant: "flat"`, malé `h`, `y` těsně pod stropem).
- Ve kterou stranu zdi jde povrch (`surfaces.side`): `front` = pravá strana ve směru a→b.
- Schody: vstupní hrana prvního stupně nesmí být u zdi, hloubka stupně aspoň 0,25 m.
