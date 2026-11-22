# Print a shopping list

1. In OffMenu, open **Me** and select **Printable documents & Kindle**.
2. In the **Document** menu, choose **Shopping list**.
3. Select **Print / Save PDF**. Your browser opens its print options. If a PDF
   destination is offered, select it to save a PDF instead of printing.

If you want to review the list first, select **Preview document**. If your
browser does not offer a PDF destination, you can still download the shopping
list as a CSV from **Shop**. Printing does not send the list by email.

## Review notes (not help copy)

- Exact keyboard journey: candidate `88522ea28676c0bc9a969db581fc97304ff4aa83`,
  compact Chromium, Guest, synthetic shopping sheet. Focus traversed the
  listed controls and the browser print handler was called once through a stub.
  No physical printing or PDF creation was tested.
- Label parity: candidate `48a39447d7d45d88f85c5d16d3d011cd262b04b4`,
  compact Arabic Chromium. The Shop hint uses the same localized/fallback
  label fragments as the controls. No Print action was executed.
- This draft is not yet linked into the product. The OffMenu help owner should
  maintain it with the Shop/Documents navigation and retest help-link routing
  and keyboard return after placement. Native host print dialogs and any PDF
  destination vary; there is no system-shortcut or PDF availability guarantee.
