# GHI Retail and Accenove workspace

This dependency-free local demo uses the original synthetic catalog. Accenove is a UI preview: AI, speech, checkout and payment processing are not connected. Prices, ratings, stock, promotions and the wallet are simulated.

## Run on Windows

1. Open PowerShell in `C:\Accenova`.
2. Run `py -m http.server 8000` or `python -m http.server 8000` if Python is installed.
3. Open `http://localhost:8000` in a browser. Stop the server with Ctrl+C.

The catalog is loaded locally over HTTP; no API key or package installation is needed. If Python is unavailable, use an existing local static server.

## Try the workspace

- Select Ask Accenove to open the expanded workspace. Use Compact mode for a chat drawer, panel collapse controls and restore buttons, or the tabs on smaller screens. Drag the dividers on desktop.
- Choose a prompt to edit, or enter your own message. Sending displays fixed catalog examples explicitly labeled as a UI preview; it does not perform discovery. Select or deselect examples and choose quantities, then explicitly add them to the shared bag.
- Change the shared bag from either the storefront or workspace. The ACCENOVA coupon automatically applies 10% to the sale subtotal, capped at ₹1,000. The floating bag above Ask Accenove shows the item count and final price. Review the totals and synthetic budget indicator; no payment can be made.
- Open settings to adjust categories, budget and preference. The budget starts at ₹10,000 and is limited to ₹1–₹25,000. The slider and number input stay in sync; a warning appears above ₹20,000 (80% of the limit). Changes do not modify the bag. Use the storefront theme button to switch light and dark.
- Browse, search, filter, open details and manually add in-stock catalog products. Category placeholders are used where images are unavailable.

The cart and settings are held in memory and reset on refresh. The assistant preview, local events and frontend calculations are not a secure payment system. Brand references are illustrative.

## Integration points and limitations

Read [CODE_GUIDE.md](CODE_GUIDE.md) for a beginner-friendly walkthrough of the files, shared state, budget controls and preview flow. The application files also include comments at their main code blocks.

`workspace.js` holds preview state and rendering; replace its fixed example generation with Milestone 02B discovery and an approved OpenAI intent service. Event rendering can consume a real, sanitized event stream. Milestone 03 must move prices, stock, coupons, approval and payment controls to a trusted backend with signed consent and replay protection. This demo has no backend, live model, actual voice service or payment execution.

Browser visual and interaction testing remains necessary, particularly responsive layout, keyboard access and divider resizing. See PROGRESS.md for checks actually performed.
