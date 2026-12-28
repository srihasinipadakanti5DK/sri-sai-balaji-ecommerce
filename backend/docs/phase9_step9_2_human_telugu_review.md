# Phase 9, Step 9.2 — Human Telugu Translation Review Package

**Project:** Sri Sai Balaji Kirana and General Stores (ShopEase)  
**Target Audience:** Customers and store staff in Medak, Telangana – 502110  
**Human Approval Status:** **PENDING HUMAN TELUGU REVIEW** (Automated & AI-assisted checks only; native-speaker approval has NOT been claimed)

---

## Priority 1 — Financial & Transactional Terminology

| Review ID | Screen / Workflow | English Source | Current Telugu Translation | Intended Meaning | Suggested Improvement (if any) | Status |
|---|---|---|---|---|---|---|
| `REV-01` | Cart / Checkout / Docs | Total Amount / Grand Total | `మొత్తం చెల్లించవలసిన మొత్తం` / `మొత్తం చెల్లింపు` | Final payable amount | `చెల్లించాల్సిన మొత్తం` is shorter & more natural for Kirana customers | Pending |
| `REV-02` | Checkout / Orders | Payment | `చెల్లింపు` | Payment | Clear & accurate | Pending |
| `REV-03` | Orders / Admin | Refund | `రీఫండ్` | Refund | Widely understood in Medak; or `వాపసు మొత్తం` | Pending |
| `REV-04` | Cart / Docs | Discount | `తగ్గింపు` | Discount | Clear & natural | Pending |
| `REV-05` | Cart / Checkout | Delivery Charge | `డెలివరీ ఛార్జీ` | Delivery fee | Clear & natural | Pending |
| `REV-06` | Notifications | Payment Failed | `చెల్లింపు విఫలమైంది` | Payment did not succeed | Clear & accurate | Pending |
| `REV-07` | Orders | Cancel Order | `ఆర్డర్ రద్దు చేయండి` | Cancel order | Clear & natural | Pending |
| `REV-08` | Orders / Docs | Tax Invoice | `పన్ను ఇన్వాయిస్` | Tax invoice | Clear & standard | Pending |
| `REV-09` | Orders / POS / Docs | Payment Receipt / Counter Receipt | `చెల్లింపు రసీదు` / `కౌంటర్ సేల్ రసీదు` | Receipt | Clear & natural | Pending |

## Priority 2 — Customer-Facing Terminology

| Review ID | Screen / Workflow | English Source | Current Telugu Translation | Intended Meaning | Suggested Improvement (if any) | Status |
|---|---|---|---|---|---|---|
| `REV-10` | Storefront | Add to Cart | `కార్ట్‌లో చేర్చండి` | Add item to cart | Clear & natural | Pending |
| `REV-11` | Checkout | Place Order | `ఆర్డర్ చేయండి` | Submit order | Clear & natural | Pending |
| `REV-12` | Cart | Continue Shopping | `షాపింగ్ కొనసాగించండి` | Continue browsing | Clear & natural | Pending |
| `REV-13` | Storefront / Checkout | Home Delivery | `హోమ్ డెలివరీ` | Delivery to address | Widely understood | Pending |
| `REV-14` | Storefront / Checkout | Store Pickup | `స్టోర్ పికప్` | Pickup at Medak store | Widely understood | Pending |
| `REV-15` | Storefront | In Stock / Out of Stock | `స్టాక్‌లో ఉంది` / `స్టాక్‌లో లేదు` | Availability | Clear & natural | Pending |
| `REV-16` | Account / Checkout | Saved Addresses | `సేవ్ చేసిన చిరునామాలు` | Saved delivery addresses | Clear & natural | Pending |
| `REV-17` | Orders | Track Order | `ఆర్డర్ ట్రాక్ చేయండి` | View order tracking | Clear & natural | Pending |
| `REV-18` | Header / Support | Customer Support | `కస్టమర్ సహాయం` | Store support desk | Clear & natural | Pending |

## Priority 3 — Administrative & POS Terminology

| Review ID | Screen / Workflow | English Source | Current Telugu Translation | Intended Meaning | Suggested Improvement (if any) | Status |
|---|---|---|---|---|---|---|
| `REV-19` | Admin Sidebar | Inventory | `ఇన్వెంటరీ` | Stock management | Widely used by store staff | Pending |
| `REV-20` | POS / Inventory | Adjust Stock | `స్టాక్ సర్దుబాటు` | Manual stock adjustment | Clear | Pending |
| `REV-21` | POS | Complete Sale | `బిల్లింగ్ పూర్తి చేయండి` | Finish counter sale | Very natural for store counter | Pending |
| `REV-22` | Admin Sidebar | Variants | `వేరియంట్లు` | Package sizes / variants | Or `ప్యాక్ పరిమాణాలు` | Pending |
| `REV-23` | Admin Sidebar | Reports | `నివేదికలు` | Sales reports | Clear | Pending |
| `REV-24` | Admin Sidebar | Customers / Staff & Permissions | `కస్టమర్లు` / `సిబ్బంది & అనుమతులు` | Customer & RBAC management | Clear | Pending |

## Priority 4 — Business Policies & Sensitive Content

| Review ID | Screen / Workflow | English Source | Current Telugu Translation | Notes | Status |
|---|---|---|---|---|---|
| `REV-25` | Footer / CMS | Return Policy | `రిటర్న్ విధానం` | CMS body text editable in Telugu via `/admin/content` (`content_te`); requires store-owner approval before publishing Telugu policy text | Pending |
| `REV-26` | Footer / CMS | Delivery Policy | `డెలివరీ విధానం` | CMS body text editable in Telugu via `/admin/content` (`content_te`); store confirms timing after order review | Pending |
| `REV-27` | Footer / CMS | Privacy Policy & Terms | `గోప్యతా విధానం` & `నిబంధనలు & షరతులు` | Legal/policy wording must be reviewed by store owner before translating CMS body | Pending |

## Representative Screenshot References (`scratch/screenshots/`)

- `01_storefront_te.png` (Customer Storefront in Telugu)
- `03_cart_te.png` (Cart & Checkout Drawer in Telugu)
- `04_orders_te.png` (Customer Orders & Invoice PDF in Telugu)
- `05_account_te.png` (Customer Account & `preferred_language` in Telugu)
- `06_admin_te.png` & `07_pos_te.png` (Admin Dashboard & Counter POS in Telugu)
- `08_mobile_360_te.png` (Mobile 360px Storefront in Telugu)
