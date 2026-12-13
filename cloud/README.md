# Cloud setup — 100% FREE (GitHub Actions)

PC band ho tab bhi video banegi aur upload hogi. Koi paisa nahi lagta.

## Kaise chalega

- Roz 4 slots par GitHub ek chhota Linux computer deta hai (06:53, 10:47, 15:11, 19:43 IST).
  Pehla slot upload karta hai. GitHub schedule late chalta hai ya drop karta hai, isliye baaki
  slots fallback hain: din ka upload ho chuka ho to wo sirf buffer top up karte hain.
- Us par wahi purana kaam chalta hai: topic → script → voice → Atlas video → upload.
- Private repo par GitHub har mahine **$12 free compute** deta hai
  (~2,000 minutes). Ek video banane me ~3-4 min, poora din (1 upload +
  1 nayi video) ~8 min. Har fallback slot ~2-3 min leta hai, isliye din ka
  total ~15 min. Mahine ka kharcha ~450 min — free limit ke andar.
- **Roz 1 upload** (7 din / hafta, pehla slot 06:53 IST). Ek din me 2 kabhi nahi.
- Schedule kabhi-kabhi thoda late ho sakta hai — isliye buffer me 3 videos
  pehle se ready rehte hain. Ek din miss hua to agle din catchup 1 video
  upload karega (roz max 1 hi, backlog ek saath nahi).

## Ek baar ka setup (5 min)

1. **Private GitHub repo** banao aur ye project push karo
   (`.env`, token files git me NAHI jayengi — `.gitignore` me band hain).
2. Repo → Settings → Secrets and variables → Actions → New repository secret.
   Teen secrets banao:

   | Secret naam | Value |
   |---|---|
   | `FACELESS_ENV` | Poori `.env` file ka content |
   | `YT_TOKEN_JSON` | Poori `youtube_token.json` ka content |
   | `YT_CLIENT_SECRET_JSON` | Poori `youtube_client_secret.json` ka content |

3. Repo → Actions tab → "Daily video" → Run workflow → pehle `mode: build`
   chala kar dekho (video banegi, upload nahi hoga). Sab sahi aaye to roz
   wala schedule khud chalega.

## Dhyaan rahe

- **Ek hi jagah chalao:** PC wala `FacelessCatchup` task band kar dena jab
  cloud on ho — warna ek din me do upload ho sakte hain.
- **60-din rule:** GitHub public repo me 60 din bina activity par schedule
  band kar deta hai. Hamara workflow har run par chhota commit karta hai,
  isliye schedule kabhi band nahi hoga.
- **YouTube token:** upload hota rahe to token khud refresh hota rahega.
  Zyada din kuch fail ho to `youtube_token.json` PC se naya bana kar secret
  update karna padega.
- **Instagram token** ~60 din me expire hota hai (Feb 2027 tak) — phir refresh.
- **Dono platform par upload = done:** video tabhi delete hoti hai jab
  YouTube AUR Instagram dono par chali jaye. Ek platform fail ho to wahi
  video agle run par SIRF usi platform par dobara jayegi (duplicate nahi),
  aur baaki platform ka roz ka upload rukega nahi. Jo platform 5 baar lagatar
  fail ho (jaise token dead) use chhod diya jaata hai — error `posted_log.json` me.
- **Space saaf:** dono upload ke baad video folder khud delete hoti hai
  (`scheduler._remove_posted_video`), local aur cloud dono par space saaf rehta hai.
- **Buffer cache:** bani hui videos GitHub cache me rehti hain (10 GB limit,
  abhi ~100 MB). Purane cache GitHub khud hata deta hai, kuch karna nahi hota.
- **Repeat topic nahi:** chune gaye topic `topics_used.txt` me judte hain aur
  git me commit hote hain, isliye cloud bhi purana topic dobara nahi leta.

## Alternative (agar Actions band ho jaye)

Oracle Cloud Always Free: 2 OCPU + 12 GB RAM wala ARM server bilkul free hai,
lekin sign-up par credit card maangta hai aur machine idle dikhe to band ho
sakti hai. Actions wala tareeka bina card ke chalta hai, isliye pehle wahi.

## Adha-adha test

Pehle `mode: build` se ek video banao aur Actions log me dekho. Phir ek din
`mode: catchup` chala kar dekho — video YouTube/Instagram par jayegi.
