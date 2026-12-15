# Daily video schedule fallback (Cloudflare Worker)

GitHub Actions ka apna cron primary trigger hai (17:00 IST). Ye Worker GitHub
par har 5 minute check karta hai 17:05–19:30 IST ke beech. Agar aaj ka
`Daily video` run missing ya failed hai to existing workflow ko `catchup`
mode me dispatch karta hai. Din me max 3 dispatches.

Workflow ka concurrency group aur `last_upload_day` state duplicate upload
rokte hain agar GitHub ka schedule late start ho.

## Cost aur permissions

Worker ek Cron Trigger use karta hai aur din me kuch hi GitHub API calls —
[Cloudflare Workers Free limits](https://developers.cloudflare.com/workers/platform/pricing/)
ke andar aata hai. GitHub Actions usage same rehta hai.

GitHub token wahi use hota hai jo webmango worker ke liye bana tha —
fine-grained PAT jisme dono repos (`webmango` + `faceless-channel`)
selected hain, `Actions: Read and write` permission. Token kabhi chat me
paste mat karo ya commit mat karo.

## Deploy

1. Node.js/npm ho to is directory me `npx wrangler login`.
2. `npx wrangler deploy`
3. `npx wrangler secret put GITHUB_TOKEN` — wahi PAT paste karo (hidden prompt).
4. Cloudflare dashboard → **Workers & Pages → faceless-daily-dispatch →
   Triggers** me Cron `*/5 11-13 * * *` (UTC) confirm karo — ye 17:00–19:55
   IST window cover karta hai.
5. **Logs** me dispatch errors dekho; GitHub Actions me naya run dikhna
   chahiye.
