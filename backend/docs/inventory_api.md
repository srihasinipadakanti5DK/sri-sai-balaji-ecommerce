# Sri Sai Balaji Kirana and General Stores — Shared Inventory & Counter Sales API Documentation

**Business:** Sri Sai Balaji Kirana and General Stores, Medak, Telangana – 502110  
**Base URL:** `http://127.0.0.1:8000`  
**Authoritative Stock Source:** `product_variants.stock`  
**Authentication:** All endpoints below require `Authorization: Bearer <admin_jwt_token>` (`require_admin`).  
- Missing or invalid token → `401 Unauthorized`  
- Non-admin customer token → `403 Forbidden`

---

## 1. Physical Counter Sale
`POST /api/admin/inventory/in-store-sale`

**Purpose:** Records a physical shop counter sale, deducts `product_variants.stock` atomically inside `BEGIN IMMEDIATE`, creates `in_store_sales` + `in_store_sale_items` snapshots, and logs `in_store_sale` movements in `stock_movements`. Physical sales are stored separately from the online delivery order queue.

### Request Fields (`InStoreSaleInput`)
| Field | Type | Required | Validation |
|---|---|---|---|
| `sale_reference` | `string` | Yes | Unique idempotency reference, 1–100 chars |
| `payment_method` | `string` | Yes | `"CASH"`, `"UPI"`, or `"CARD"` |
| `customer_name` | `string` | No | Max 100 chars |
| `notes` | `string` | No | Max 500 chars |
| `items` | `array` | Yes | Non-empty list of `{variant_id (>0), product_id (optional >0), quantity (>0)}`; duplicate `variant_id`s in one request are rejected (`422`) |

### Example Request
```json
{
  "sale_reference": "POS-20261208-001",
  "payment_method": "CASH",
  "customer_name": "Walk-in Customer",
  "notes": "Counter #1",
  "items": [
    { "variant_id": 1, "product_id": 1, "quantity": 3 }
  ]
}
```

### Example Response (`201 Created`)
```json
{
  "status": "success",
  "already_recorded": false,
  "sale": {
    "id": 1,
    "sale_reference": "POS-20261208-001",
    "payment_method": "CASH",
    "total_amount": 180.0,
    "customer_name": "Walk-in Customer",
    "notes": "Counter #1",
    "created_by": 1,
    "created_at": "2026-12-08 15:00:00"
  },
  "items": [
    {
      "id": 1,
      "sale_id": 1,
      "product_id": 1,
      "variant_id": 1,
      "product_name": "Sona Masoori Rice",
      "variant_label": "Standard",
      "sku": "RICE-1KG",
      "unit_price": 60.0,
      "quantity": 3,
      "line_total": 180.0
    }
  ]
}
```

### Idempotency & Error Behavior
- **Identical retry:** Returns `201 Created` with `"already_recorded": true` and the existing sale without deducting stock again.
- **Conflicting retry** (same `sale_reference`, different items/payment/customer/notes): Returns `409 Conflict`.
- **Errors:** `401`, `403`, `404` (variant not found or `product_id` mismatch), `409` (inactive product/variant or insufficient stock), `422` (validation failure).

---

## 2. Restock
`POST /api/admin/inventory/restock`

**Purpose:** Adds newly received supplier stock to a variant and records a `restock` movement.

### Request Fields (`RestockInput`)
| Field | Type | Required | Validation |
|---|---|---|---|
| `variant_id` | `integer` | Yes | `> 0` |
| `quantity` | `integer` | Yes | `> 0` |
| `reason` | `string` | Yes | 1–300 chars |
| `supplier_reference` | `string` | No | Max 100 chars (stored in `reference_id`) |
| `notes` | `string` | No | Max 500 chars |

### Example Request
```json
{
  "variant_id": 1,
  "quantity": 20,
  "reason": "Supplier delivery",
  "supplier_reference": "SUP-2026-042",
  "notes": "Morning batch"
}
```

### Example Response (`200 OK`)
```json
{
  "status": "success",
  "message": "Stock replenished",
  "stock_before": 5,
  "stock_after": 25,
  "movement_id": 12,
  "variant": { "id": 1, "stock": 25, "low_stock_threshold": 5 }
}
```
- **Errors:** `401`, `403`, `404` (variant not found), `422` (invalid fields or `quantity <= 0`).

---

## 3. Stock Adjustment
`POST /api/admin/inventory/adjust`

**Purpose:** Applies manual stock corrections (positive or negative) for physical counts, damaged goods, or expired stock, preventing negative resulting stock.

### Request Fields (`StockAdjustInput`)
| Field | Type | Required | Validation |
|---|---|---|---|
| `variant_id` | `integer` | Yes | `> 0` |
| `quantity_change` | `integer` | Yes | Non-zero (`!= 0`) |
| `reason` | `string` | Yes | 1–300 chars |
| `notes` | `string` | No | Max 500 chars |

### Example Request
```json
{
  "variant_id": 1,
  "quantity_change": -1,
  "reason": "Damaged packet",
  "notes": "Torn during shelf stacking"
}
```

### Example Response (`200 OK`)
```json
{
  "status": "success",
  "message": "Stock adjusted",
  "stock_before": 25,
  "stock_after": 24,
  "movement_id": 13,
  "variant": { "id": 1, "stock": 24 }
}
```
- **Errors:** `401`, `403`, `404` (variant not found), `409` (would result in negative stock), `422` (`quantity_change == 0` or invalid fields).

---

## 4. Sellable Stock Return
`POST /api/admin/inventory/return`

**Purpose:** Restocks confirmed sellable goods returned from a specific online order or physical counter sale. Damaged or unsellable items are rejected and never added to sellable stock.

### Request Fields (`StockReturnInput`)
| Field | Type | Required | Validation |
|---|---|---|---|
| `variant_id` | `integer` | Yes | `> 0` |
| `quantity` | `integer` | Yes | `> 0` |
| `reason` | `string` | Yes | 1–300 chars |
| `return_reference` | `string` | Yes | Unique per return (`idx_stock_movements_return_ref`), 1–100 chars |
| `source_type` | `string` | Yes | `"online_order"` or `"in_store_sale"` |
| `source_reference` | `string` | Yes | Original `order_number` or `sale_reference` |
| `is_sellable` | `boolean` | Yes | Must be `true` to restock (`false` → `409`) |
| `notes` | `string` | No | Max 500 chars |

### Example Request
```json
{
  "variant_id": 1,
  "quantity": 1,
  "reason": "Unopened pack returned by customer",
  "return_reference": "RET-20261208-001",
  "source_type": "in_store_sale",
  "source_reference": "POS-20261208-001",
  "is_sellable": true
}
```

### Example Response (`200 OK`)
```json
{
  "status": "success",
  "message": "Sellable return restocked",
  "stock_before": 24,
  "stock_after": 25,
  "movement_id": 14,
  "variant": { "id": 1, "stock": 25 }
}
```
- **Errors:** `401`, `403`, `404` (source order/sale or variant not found in source), `409` (`is_sellable` is `false`, duplicate `return_reference`, cancelled order, or cumulative returns exceed sold quantity), `422` (validation failure).

---

## 5. Inventory Movement History
`GET /api/admin/inventory/movements`

**Purpose:** Lists audited `stock_movements` records in reverse chronological order with optional filtering and pagination.

### Query Parameters
- `variant_id` (`int`, optional)
- `product_id` (`int`, optional)
- `movement_type` (`string`, optional: `online_sale`, `online_cancellation`, `in_store_sale`, `restock`, `adjustment`, `return`)
- `date_from` (`string`, optional, inclusive lower bound on `created_at`)
- `date_to` (`string`, optional, inclusive upper bound on `created_at`)
- `limit` (`int`, default `50`, `1–200`)
- `offset` (`int`, default `0`, `>= 0`)

### Example Response (`200 OK`)
```json
{
  "status": "success",
  "total": 1,
  "limit": 50,
  "offset": 0,
  "movements": [
    {
      "id": 14,
      "product_id": 1,
      "product_name": "Sona Masoori Rice",
      "variant_id": 1,
      "variant_label": "Standard",
      "sku": "RICE-1KG",
      "movement_type": "return",
      "quantity_change": 1,
      "stock_before": 24,
      "stock_after": 25,
      "reason": "Unopened pack returned by customer",
      "reference_id": "RET-20261208-001",
      "source_type": "in_store_sale",
      "source_reference": "POS-20261208-001",
      "notes": null,
      "created_by": 1,
      "created_at": "2026-12-08 15:05:00"
    }
  ]
}
```

---

## 6. Low-Stock Alerts
`GET /api/admin/inventory/low-stock`

**Purpose:** Lists active variants of active products whose `product_variants.stock <= product_variants.low_stock_threshold`, grouped into `out_of_stock` (`stock == 0`) and `approaching_low_stock` (`0 < stock <= low_stock_threshold`).

### Example Response (`200 OK`)
```json
{
  "status": "success",
  "out_of_stock": [],
  "approaching_low_stock": [
    {
      "variant_id": 2,
      "product_id": 2,
      "product_name": "Cooking Oil",
      "variant_name": "Standard",
      "sku": "OIL-1L",
      "stock": 3,
      "low_stock_threshold": 5,
      "status": "approaching_low_stock"
    }
  ]
}
```
*(Note: `GET /api/admin/dashboard` also uses `product_variants.stock <= product_variants.low_stock_threshold` for `low_stock_products`.)*
