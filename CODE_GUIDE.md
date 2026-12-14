# Guide to the Accenova demo code

This guide explains the application's current local implementation. The code is a prototype: its comments and documentation do not make its browser-side cart or budget a secure payment system.

## How the files fit together

1. `index.html` provides the storefront's visible sections, the product and bag dialogs, and the preference controls. Its element IDs connect the markup to JavaScript.
2. `styles.css` defines the storefront appearance, theme variables, responsive layouts and floating shortcuts. `workspace.css` applies the same theme variables to the workspace panels.
3. `app.js` loads the catalog, renders products, handles the shared bag and manages the budget controls. It loads before `workspace.js` because the workspace uses its state and functions.
4. `workspace.js` creates the assistant preview, renders the workspace and listens for customer actions. Its recommendations are fixed catalog examples, not AI output.
5. `data/Accenova_products_v3.json` is the catalog source. Product IDs, prices and inventory come from this file; the UI does not change it.

## Storefront and shared bag

`products` contains the loaded catalog. `cart` is a `Map`: each key is a product ID and its value is the quantity. `byId` finds a catalog record. `changeCart` limits quantities to the record's synthetic stock; `renderCart` recalculates all displayed bag totals. `couponDiscount` applies the synthetic ACCENOVA promotion to the sale subtotal, with a ₹1,000 cap. The header, floating shortcut, bag dialog and workspace all read the same cart.

Product card and detail functions create HTML from catalog fields. `escapeHTML` protects the generated markup when text is inserted. Event delegation means one document-level listener handles actions on cards created later during filtering. Search, price and category filters use the catalog fields; there is no external service.

## Budget and preferences

The HTML starts both budget controls at ₹10,000 with a ₹1 minimum and ₹25,000 maximum. `budget(value)` in `app.js` rounds and clamps a value, synchronizes the slider and number field, colors the slider according to its current percentage and warns above 80% (₹20,000). Saving copies the number into `workspaceState.budget`; resetting returns the form to the default. These settings do not remove cart items or authorize payment. Browser state is not trusted for financial enforcement.

## Workspace and preview

`workspaceState` stores the in-memory mode, budget, preference, preview recommendations and events. The workspace extends it with panel visibility and the active tab. `renderWorkspace` derives spending from `cart` and renders the budget summary, items and coupon. `projected` totals selected recommendations separately. The customer must choose **Add selected items to bag** before `changeCart` adds anything.

`eventLog` records observable local UI interactions, such as a preference save or bag change. It does not show model reasoning, API activity or security checks. Sending a message displays a labeled animation and fixed in-stock examples. The disabled voice buttons do not request microphone access. The preview and its event display are intended replacement points for future approved services.

`layout` switches panels between visible and collapsed; responsive CSS uses tabs on narrower screens. Pointer handlers adjust panel widths. Dialogs provide product details, cart review and preferences. The `data-*` attributes on buttons identify actions for the delegated event handlers.

## Editing and testing

Run the local server as described in `README.md`. The page is `frontend/index.html`, styles are in `frontend/css/`, and scripts are in `frontend/js/`. After changing JavaScript, run `node --check frontend/js/app.js` and `node --check frontend/js/workspace.js` if Node.js is installed. Then use a browser to verify both themes, catalog filters, bag synchronization, the coupon and budget boundaries. Keep `PROGRESS.md` honest about tests actually run and remaining limitations.
