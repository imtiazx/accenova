# Deploying Accenove for judges (free, on Render)

This puts the whole app (store, Accenove chat with text, voice and photo, Lab, orders) on a public HTTPS address such as
`https://accenova.onrender.com`. Judges open it, sign in with any name and password, and test with their own account.
Payments stay simulated INR.

## Why Render
- Free web service with HTTPS and no card needed. The address is `<service name>.onrender.com`, so naming the service
  `accenova` gives `accenova.onrender.com` if that name is still free on Render (otherwise Render adds a short suffix).
- A `.com` of our own (for example accenova.com) is not free; if we buy one later, Render can attach it to the same service.
- Checked December 2026: Fly.io has no free tier, Koyeb's free compute now needs a card or is gone, and Hugging Face has
  restricted free Docker Spaces. Re-check Render's current limits at https://render.com/docs/free before the demo.

## Limits of the free plan (tell the team, not hidden from judges)
- **Sleeps after 15 minutes without visitors**; the next visit takes about a minute to wake. Fix: a free uptime monitor
  (step 6) visits `/api/health` every 5 minutes so it stays awake. One service running all month fits the 750 free hours.
- **No permanent disk**: the SQLite database (accounts, carts, orders, Lab evidence) starts empty after every restart,
  redeploy or sleep. Judges simply sign in again (a new name creates an account). Do not rely on old orders being there.
- **5 GB of bandwidth a month** on the free workspace. The store's photos are about 15 MB in total, so this covers a few
  hundred full visits.
- 512 MB memory and a small CPU share: fine for a demo, slower than a laptop.

## What is protected
- The OpenAI key and model are set only in Render's dashboard (environment variables). They are not in git, not sent to
  the browser, and `render.yaml` holds no secret.
- The app accepts requests only for its own host name (`RENDER_EXTERNAL_HOSTNAME`, set by Render, or `ACCENOVE_PUBLIC_HOST`),
  with the same custom header and same-origin checks as before. Cookies are HTTPS-only there.
- AI requests are capped: 60 per account per hour and 2,000 per day for the whole server (`AGENT_REQUESTS_PER_HOUR`,
  `AGENT_REQUESTS_PER_DAY`). Also set a monthly spend limit on the OpenAI project (step 7).

## Steps (about 15 minutes, done by you)
1. **Commit** the current work (see the commands in the thread) and check `git status` is clean.
2. **Create a GitHub repository** named `accenova` at https://github.com/new (private is fine). Do not add a README there.
3. **Push** from PowerShell in `C:\Accenova` (replace `<your-user>`):
   ```powershell
   git remote add origin https://github.com/<your-user>/accenova.git
   ```
   ```powershell
   git push -u origin master
   ```
   Before pushing, confirm `git ls-files | Select-String "\.env$|sqlite|reference/"` prints nothing.
4. **Sign up at https://render.com** with your GitHub account and allow Render to read the `accenova` repository.
5. **Deploy the Blueprint**: in Render choose New, then Blueprint, pick the `accenova` repository. Render reads
   `render.yaml` and asks for two values: `OPENAI_API_KEY` (paste the key) and `OPENAI_MODEL` (for example `gpt-5.4-mini`).
   Optional: add `OPENAI_VISION_MODEL` and `OPENAI_TRANSCRIBE_MODEL` under the service's Environment tab.
   The first build takes a few minutes. When it says Live, open the address it shows.
6. **Keep it awake** (optional but recommended before judging): create a free monitor at https://uptimerobot.com,
   type HTTP(s), URL `https://<your address>/api/health`, every 5 minutes.
7. **Cap spending** in the OpenAI dashboard: give this key its own project with a monthly budget.
8. **Smoke test** on the live address: sign in, ask Accenove for earbuds, send one photo from `images/test_images`,
   approve a payment, run "Run all" in the Lab, open Orders. Then share the address with the judges.

## Updating the live site
`autoDeploy` is off, so pushing does not change the live site by itself. After `git push`, open the service in Render and
choose Manual Deploy, then Deploy latest commit. Remember that a deploy starts the database empty.
