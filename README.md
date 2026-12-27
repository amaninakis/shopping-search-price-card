# Shopping Search Card

Home Assistant's own to-do list card, with a search box on top.

- **Search as you type**, completed items included. Accents and capitals don't matter: `γαλα` finds `Γάλα`.
- **Uncheck an item and it returns to the top** of the list, so you don't type or add it twice.
- **Everything else is the built-in card**: editing, due dates, drag and drop, menus and settings.
- **Supermarket prices in Greece**, optional: link an item to a product and see where it is on sale. Nothing is asked from the price site until you search for a product.

In English and Greek. [Οδηγίες στα ελληνικά](#ελληνικά)

## Install

You need Home Assistant 2026.12 or newer.

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=amaninakis&repository=shopping-search-price-card&category=integration)

1. Open the link above, or go to **Settings > Marketplace**, add `https://github.com/amaninakis/shopping-search-price-card` from a link as an **integration**, and install it.
2. Go to **Settings > Devices & services > Add integration** and choose **Shopping Search**.
3. Reload the page, edit a dashboard and add the **Shopping Search Card**.

The card loads by itself: there is no dashboard resource to add.

For long lists, turn on **Hide completed items** in the card's settings. Search still finds them, and the list stays fast.

## Prices (Greece)

Tap **€** next to an item, search for the product and pick it. Choose your shops, in order of preference, in the card's settings.

If you don't want prices, turn them off when you add the Shopping Search integration, or later in its settings. To hide them on one card only, use that card's settings.

| Label | Meaning |
| --- | --- |
| On sale (green) | The shop marks the product as on sale |
| Holiday offer (green) | The product is in the national holiday scheme; check that your shop takes part |
| Price drop (green) | At least 5 % below the shop's usual price, after a week of remembered prices |
| Reduced price | The product is in the national price reduction scheme |

**This is not an official app.** It isn't connected with, or endorsed by, the authority that runs [posokanei.gov.gr](https://posokanei.gov.gr/). The site has no official interface for apps, so prices can stop working at any time. Always check the price in the shop.

To be light on the site, Home Assistant sends one request per linked, active item a day, only if someone opens the card, with at least five seconds between requests. If the site refuses, it is left alone for a day. Please don't change this to work around a refusal.

**What is sent:** the text you type in the price search and the ids of linked products go from your Home Assistant to posokanei.gov.gr. Your shopping list isn't sent. Links and prices are stored in your Home Assistant only.

## If something goes wrong

- **The card isn't in the card picker:** reload the page, or close and reopen the app.
- **The search box is missing:** an update changed the built-in card. Your list still works. Please open an issue with your Home Assistant version.
- **You used the card as a file before:** remove `shopping-search-card.js` from **Settings > Dashboards > Resources**, or the old version stays active.

## Ελληνικά

Η κάρτα λίστας εργασιών του Home Assistant, με αναζήτηση.

1. Στο **Ρυθμίσεις > Marketplace** προσθέστε το `https://github.com/amaninakis/shopping-search-price-card` από σύνδεσμο ως ενσωμάτωση και εγκαταστήστε το.
2. Στις **Συσκευές & υπηρεσίες** προσθέστε την ενσωμάτωση **Shopping Search**. Αν δεν θέλετε τις τιμές, απενεργοποιήστε τες εκεί.
3. Ανανεώστε τη σελίδα και προσθέστε την κάρτα **Shopping Search Card** σε έναν πίνακα ελέγχου.
4. Για τιμές, πατήστε **€** δίπλα σε ένα είδος και επιλέξτε το προϊόν.

Η εφαρμογή είναι ανεπίσημη και δεν συνδέεται με την αρχή που λειτουργεί το posokanei.gov.gr. Οι τιμές μπορεί να σταματήσουν να ενημερώνονται οποιαδήποτε στιγμή. Ελέγχετε πάντα την τιμή στο κατάστημα.

## License

[AGPL-3.0-or-later](LICENSE)
