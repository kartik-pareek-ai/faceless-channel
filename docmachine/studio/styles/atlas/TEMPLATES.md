# Atlas: templates

History, geography, empires, wars, exploration and trade. An antique map with real coastlines (Natural Earth), a red pen for routes and armies, parchment cards. For any film set before today (Rome, the Middle Ages, Napoleon) put `"era": "ancient"` at the top of script.json: modern borders and country names disappear, so only the coast and your own labels show. A single scene can switch back with `"era": "modern"` in its show.

Set `"style": "atlas"` in script.json. Suggested music: warm or epic.
Each scene is `{ "say": "...", "show": { "t": "<template>", ...props } }`. Props in [brackets] are lists. `at` is always a word from that scene's narration.

| Template | Use it for |
|---|---|
| `map` | The general map scene. |
| `journey` | A journey: places ink in as they are named, the camera follows the traveller. |
| `empire` | An empire grows: each stage adds lands as its year is spoken. |
| `globe` | A turning globe that settles on a place. |
| `title` | Opening title over a slow drift across the map. |
| `chapter` | Chapter card on parchment. |
| `year` | A big year over a darkened map. |
| `pin` | Zoom to one place with a card. |
| `stat` | A large number over the map. |
| `timeline` | Dates along a parchment ribbon. |
| `quote` | A quotation on parchment, words darkening as they are read. |
| `battle` | Two sides, their lands and their armies. |
| `points` | Two to four points on parchment, each with a red numeral, appearing on their words. |

## map

The general map scene.

Props: `{ view, to, moveAt, highlight:[{iso:[...], color, at}], labels:[{name, lon, lat, kind, at, note, side}], routes:[{pts, at, color, dash}], arrows:[{pts, at, color, width}], title, sub }`

```json
{"say":"It began in Chang'an, the capital of Han China, and ran west through Dunhuang and Samarkand.","show":{"t":"map","view":{"lon":100,"lat":35,"span":60},"to":{"lon":80,"lat":38,"span":70},"highlight":[{"iso":["CHN"],"color":"#b8322a","at":"Han"}],"labels":[{"name":"Chang'an","lon":108.9,"lat":34.3,"at":"Chang'an"},{"name":"Dunhuang","lon":94.7,"lat":40.1,"at":"Dunhuang"},{"name":"Samarkand","lon":66.97,"lat":39.65,"at":"Samarkand","side":"left"},{"name":"Gobi Desert","lon":104,"lat":43,"kind":"region","size":0.8}],"routes":[{"pts":[[108.9,34.3],[103.8,36.1],[94.7,40.1],[87.6,43.8],[75.9,39.5],[66.97,39.65]],"at":"west","dur":4}],"title":"The Silk Road","sub":"Eastern route"}}
```

## journey

A journey: places ink in as they are named, the camera follows the traveller.

Props: `{ places:[{name, lon, lat, at, side}], mode:'ship'|'plane'|'army'|'caravan', title, sub, span }`

```json
{"say":"Merchants carried silk from Chang'an to Kashgar, Merv, Baghdad and finally Constantinople.","show":{"t":"journey","mode":"caravan","title":"A merchant's year","places":[{"name":"Chang'an","lon":108.9,"lat":34.3},{"name":"Kashgar","lon":75.99,"lat":39.47},{"name":"Merv","lon":61.83,"lat":37.66},{"name":"Baghdad","lon":44.36,"lat":33.31},{"name":"Constantinople","lon":28.98,"lat":41.01,"side":"left"}]}}
```

## empire

An empire grows: each stage adds lands as its year is spoken.

Props: `{ name, color, view, stages:[{year, iso:[...], at, label}] }`

```json
{"say":"In twelve oh six Genghis Khan united the tribes. By twelve twenty seven his empire stretched to the Caspian. By twelve fifty nine it was the largest land empire in history.","show":{"t":"empire","name":"The Mongol Empire","view":{"lon":85,"lat":45,"span":110},"color":"#7a5a2b","stages":[{"year":1206,"iso":["MNG"],"at":"oh","label":"The tribes unite"},{"year":1227,"iso":["CHN","KAZ","UZB","KGZ","TKM","TJK"],"at":"twenty","label":"Genghis Khan dies"},{"year":1259,"iso":["IRN","AFG","IRQ","KOR","RUS","UKR","GEO","ARM","AZE"],"at":"fifty","label":"At its height"}]}}
```

## globe

A turning globe that settles on a place.

Props: `{ lon, lat, highlight:[{iso, color}], name, sub, labels }`

```json
{"say":"Seen from space, the road crossed a third of the world.","show":{"t":"globe","lon":75,"lat":35,"name":"Eurasia","sub":"6,400 km of road","highlight":[{"iso":["CHN","KAZ","UZB","IRN","TUR"],"color":"#b8322a"}]}}
```

## title

Opening title over a slow drift across the map.

Props: `{ title, sub, kicker, view }`

```json
{"say":"The Silk Road joined two worlds for more than a thousand years.","show":{"t":"title","kicker":"A history in maps","title":"The Road That Built the World","sub":"The Silk Road, 130 BC to 1453","view":{"lon":70,"lat":35,"span":110}}}
```

## chapter

Chapter card on parchment.

Props: `{ n, title, sub }`

```json
{"say":"Chapter one. The empire of the Han.","show":{"t":"chapter","n":1,"title":"Silk and Iron","sub":"Han China, 130 BC"}}
```

## year

A big year over a darkened map.

Props: `{ year, label, view, from }`

```json
{"say":"Fourteen fifty three.","show":{"t":"year","year":1453,"label":"The fall of Constantinople","view":{"lon":29,"lat":41,"span":25}}}
```

## pin

Zoom to one place with a card.

Props: `{ name, lon, lat, span, from, note, facts:[{label, value}] }`

```json
{"say":"Samarkand, the jewel of the road.","show":{"t":"pin","name":"Samarkand","lon":66.97,"lat":39.65,"note":"Modern Uzbekistan","facts":[{"label":"Founded","value":"7th century BC"},{"label":"Known for","value":"Paper, silk, astronomy"}]}}
```

## stat

A large number over the map.

Props: `{ value, prefix, suffix, label, sub, at, view, decimals }`

```json
{"say":"Six thousand four hundred kilometres.","show":{"t":"stat","value":6400,"suffix":" km","label":"Length of the main route","view":{"lon":70,"lat":38,"span":80}}}
```

## timeline

Dates along a parchment ribbon.

Props: `{ title, events:[{when, label, at}] }`

```json
{"say":"From Han silk to the Ottoman conquest.","show":{"t":"timeline","title":"The Silk Road","events":[{"when":"130 BC","label":"Han envoys open the road"},{"when":"751","label":"Paper reaches the West"},{"when":"1271","label":"Marco Polo sets out"},{"when":"1453","label":"Constantinople falls"}]}}
```

## quote

A quotation on parchment, words darkening as they are read.

Props: `{ text, by, role }`

```json
{"say":"I have not told half of what I saw.","show":{"t":"quote","text":"I have not told half of what I saw.","by":"Marco Polo","role":"said on his deathbed, 1324"}}
```

## battle

Two sides, their lands and their armies.

Props: `{ view, to, a:{name, iso, color, arrows}, b:{...}, title, sub }`

```json
{"say":"Rome and Parthia fought for the road.","show":{"t":"battle","view":{"lon":42,"lat":36,"span":40},"title":"Battle of Carrhae","sub":"53 BC","a":{"name":"Rome","iso":["TUR","SYR"],"color":"#b8322a","arrows":[{"pts":[[36,37],[38,37.5],[39.5,36.9]]}]},"b":{"name":"Parthia","iso":["IRN","IRQ"],"color":"#2f6f8a","arrows":[{"pts":[[45,34],[42,35.5],[40,36.6]]}]},"labels":[{"name":"Carrhae","lon":39.03,"lat":36.87}]}}
```

## points

Two to four points on parchment, each with a red numeral, appearing on their words.

Props: `{ title, items:[text or {text, at}] }`

```json
{"say":"Short journeys, goods passed from hand to hand, and the price rose at every stop.","show":{"t":"points","title":"How the trade worked","items":[{"text":"Short journeys, not one long one","at":"Short"},{"text":"Goods passed from hand to hand","at":"hand"},{"text":"The price rose at every stop","at":"price"}]}}
```

