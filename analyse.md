# MAFORGEX POS — Project analysis

A feature-by-feature walkthrough of the application: what each module does for
the shop, how it works under the hood, and which classes own it. Written from
the code, `CLAUDE.md`, `ARCHITECTURE.md` and the route/config files on
2026-10-26 (branch `feature/frontend-styling-claude`).

> Where `ARCHITECTURE.md` (code-read 2026-08-18) and the current code disagree,
> this document follows the code; differences are listed in §19.

---

## Contents

1. [What the application is](#1-what-the-application-is)
2. [Tech stack and runtime](#2-tech-stack-and-runtime)
3. [Request lifecycle, routing and authorization](#3-request-lifecycle-routing-and-authorization)
4. [Navigation map (the screens a user sees)](#4-navigation-map-the-screens-a-user-sees)
5. [Authentication and accounts](#5-authentication-and-accounts)
6. [Point of sale (Caisse)](#6-point-of-sale-caisse)
7. [Invoices, payments and collection](#7-invoices-payments-and-collection)
8. [Invoice corrections: returns, cancellation, replacement, credit notes](#8-invoice-corrections-returns-cancellation-replacement-credit-notes)
9. [Tax (TVA) and money rounding](#9-tax-tva-and-money-rounding)
10. [Products, catalogue and stock ledger](#10-products-catalogue-and-stock-ledger)
11. [Stock write-offs (expired / damaged)](#11-stock-write-offs-expired--damaged)
12. [Purchases and supplier payments](#12-purchases-and-supplier-payments)
13. [Commercial documents: quotes, sales orders, delivery notes](#13-commercial-documents-quotes-sales-orders-delivery-notes)
14. [Customers and suppliers](#14-customers-and-suppliers)
15. [Expenses (Charges) and the monthly model](#15-expenses-charges-and-the-monthly-model)
16. [Reports](#16-reports)
17. [Notifications and reminders](#17-notifications-and-reminders)
18. [Settings, users, roles and permissions](#18-settings-users-roles-and-permissions)
19. [Cross-cutting systems](#19-cross-cutting-systems)
20. [Console commands and scheduling](#20-console-commands-and-scheduling)
21. [Testing and tooling](#21-testing-and-tooling)
22. [Known gaps and documentation drift](#22-known-gaps-and-documentation-drift)

---

## 1. What the application is

MAFORGEX POS is a **point-of-sale and inventory system for a single shop in
Morocco**. It covers the whole commercial loop:

```
 Suppliers ──purchase──▶ STOCK ──sale (till)──────────▶ Invoice (FA) ──▶ payments / due
                          │    ──quote → order → delivery note → Invoice
                          │    ──write-off (expired / damaged)
                          ▲
                          └── returns / exchanges (credit notes AV)

 Overheads (rent, salaries…) ──▶ Expenses, by accounting month
 Everything ──▶ Reports (sales, inventory, losses, receivables, payables, expenses)
```

- Currency is fixed: Moroccan dirham (`MAD`, displayed `1 234,50 DH`).
- Interface in **French (default) and Arabic (RTL)**; printed documents always
  in one fixed language.
- Single store: no branches, no multi-currency.
- Accounting-grade guarantees: invoices are immutable, every stock change is a
  ledger row, numbering is gap-free, all money is computed in integer cents.

---

## 2. Tech stack and runtime

| Layer | Technology |
|---|---|
| Backend | Laravel 10, PHP 8.1+ (8.2 in Docker) |
| Database | MySQL 8 |
| Views | Blade + AdminLTE 3 / Bootstrap 4.6 (admin), Bootstrap 5.3 (auth screens) |
| Interactivity | jQuery + DataTables on every admin page, plus **four React 18 islands** |
| Front build | Vite 4; `public/build` is **committed** |
| Key packages | spatie/laravel-permission, yajra/laravel-datatables, barryvdh/laravel-dompdf, maatwebsite/excel, intervention/image, laravel/socialite |
| Containers | `maforgex-pos-app` (PHP-FPM), `maforgex-pos-node` (Vite), `maforgex-pos-db` (MySQL), `maforgex-pos-nginx` (published on http://localhost:8080 on this machine) |

**React islands** (`resources/js/app.jsx` mounts by DOM id; a Blade view must
declare `@section('react-island', true)` to load the bundle):

| DOM id | Component | Screen |
|---|---|---|
| `#cart` | `components/Pos.jsx` | The till |
| `#purchase` | `components/Purchase/Purchase.jsx` | Purchase entry / edit |
| `#document-editor` | `components/Document/DocumentEditor.jsx` | Quote / order / delivery-note editor |
| `#order-correction` | `components/Order/OrderCorrection.jsx` | Invoice replacement / exchange |

Everything else is server-rendered Blade with DataTables.

---

## 3. Request lifecycle, routing and authorization

```
HTTP request
 ├─ "web" group: cookies, session, CSRF, bindings, SetLocale (interface language)
 ├─ "admin" middleware (all /admin/*): Auth::check() ONLY
 ├─ "document.locale" (printables only): forces config('app.document_locale')
 ├─ Controller: abort_if(!auth()->user()->can('<permission>'), 403)   ← the real gate
 └─ Response: Blade | DataTables JSON | API JSON
```

- **All admin routes** live in one group in `routes/web.php` (prefix `admin`,
  name prefix `backend.admin.`), plus `routes/documents.php` and
  `routes/expenses.php` required inside it. `routes/api.php` is unused.
- **Route middleware grants nothing.** Authorization is the `abort_if` in each
  controller action, with spatie permissions named `<entity>_<action>`, seeded
  in `RolePermissionSeeder` (newer modules add theirs via migrations).
- **Invoice corrections** add `App\Policies\OrderPolicy` (permission *and*
  state), FormRequests that re-check the permission in `authorize()`, and a
  final state re-check under the row lock in `InvoiceCorrectionService`.
- **One URL, three response shapes**: `index` actions answer
  `ajax()` → DataTables JSON, `wantsJson()` → API JSON for React, else Blade.
- Some POS endpoints are called by React through hard-coded paths
  (`/admin/cart/*`, `/admin/order/create`, `/admin/get/products`,
  `/admin/get/customers`, `/admin/create/customers`) and have no usable route name.
- `/admin` redirects to the till (the dashboard was removed).

---

## 4. Navigation map (the screens a user sees)

Navigation is data: `resources/views/backend/layouts/nav-map.php` lists
sections, tabs and the permissions (`any`) that reveal them; rendered by
`layouts/topnav.blade.php` (horizontal top bar) and `layouts/subnav.blade.php`
(tab row when a section has ≥ 2 visible tabs). Hiding a link never authorizes
anything.

| Section | Tabs |
|---|---|
| **Caisse** | The till |
| **Produits** | Product list · New product · Import products · Stock write-offs · Categories · Brands · Units |
| **Ventes** | Invoices · Credit notes (avoirs) |
| **Documents** | Quotes · Sales orders · Delivery notes (one tab per type in `config/documents.php`) · Invoice register |
| **Achats** | Purchase list · New purchase |
| **Charges** | Month's expenses · New expense · Annual view · Recurring expenses · Expense categories |
| **Rapports** | Sales summary · Sales detail · Inventory · Losses & best sellers · Top customers · Customer receivables · Unpaid purchases |
| **Gestion** (dropdown) | *People*: Customers, Suppliers · *Users*: Users, Roles, Permissions · *Settings*: General settings |

The top bar also holds the notification bell, language switch, dark-mode
toggle and account menu (profile, logout).

---

## 5. Authentication and accounts

- **Login / sign-up / logout** — hand-rolled in `AuthController`; each action is
  a `Route::match(['get','post'])` that both renders and handles its form.
  Login and the reset steps are rate-limited (`throttle:auth`: 10/min per
  e-mail + IP; resend OTP 5/min).
- **Password reset by OTP** — `forget-password` sends a code
  (`App\Mail\PasswordReset`, stored in `ForgetPassword`), `new-password`
  checks it, `password-reset` sets the new password, `resend-otp` re-sends.
- **Google login** — Socialite (`GoogleController`).
- **Language switch** — `GET locale/{locale}` (works before login so auth
  screens translate too).
- **Profile** — `admin/profile` (view + update, avatar through
  `ValidImageType`).
- **Demo account guard** — `demoUserCheck()` hard-blocks edits to
  `demo@qtecsolution.net` (seeded admin, password `87654321`).

---

## 6. Point of sale (Caisse)

**Screen**: `admin/cart` → `Pos.jsx` + `Cart.jsx`.

### What the cashier can do
- Browse a product grid (only active products in stock — `scopeActive()` +
  `scopeStocked()`), filter by category/brand (`GET /admin/get/product-filters`),
  search by name, and **scan a barcode**: a HID scanner types into the
  barcode field, which matches `products.sku` exactly; a single hit is added
  to the cart automatically (with a beep).
- Infinite scroll through the catalogue (pages of 96).
- Add to cart, increment, decrement, type a quantity, remove a line, empty the
  cart. The server refuses any quantity above stock (HTTP 400 with the
  available `stock`); the card is disabled once the cart holds the whole stock;
  a "Stock faible" badge shows at ≤ 5.
- Choose a customer (default walk-in client id 1, "Client de passage") or
  **create one on the spot** through the "Ajouter un client" modal, which uses
  the same `CustomerRequest` and type-dependent fields as the Clients pages.
- Apply a global order discount, enter the amount tendered, choose the
  **payment method** (cash, card, cheque, bank transfer, other), and validate.
- After validation the browser goes to `orders/pos-invoice/{id}` — the
  printable ticket.

### How it works
- The cart is a **database table** (`pos_carts`, one row per user + product),
  so it survives logout and is shared across tabs of the same account.
- ⚠️ **Loading `/admin/cart` as HTML empties the user's cart** (deliberate
  "fresh till"), and `/admin` redirects there.
- `PUT /admin/order/create` (`OrderController@store`) locks the cart rows and
  products (ascending id), re-checks stock, then:
  1. `App\Sales\InvoiceWriter` creates the invoice (lines through
     `TaxCalculator`, gap-free number `FA-2026-0001`, customer/line snapshots,
     history row, `sale` stock movements). The invoice is born unpaid.
  2. `App\Sales\Settlement::receive()` records the payment with the chosen
     method. Payment is capped at the total; the surplus is change given back.
- Responsive layout: product grid column counts per viewport (6 → 1), and
  below 900px the cart becomes a bottom sheet (focus trap, Escape, keyboard
  offset).

---

## 7. Invoices, payments and collection

**Screens**: Ventes › Factures (`admin/orders`), invoice page
`admin/orders/{id}`, Documents › Factures (invoice register).

- **Invoice list** — server-side paginated, filterable by state.
- **Invoice page** — lines, totals, payments, linked documents, status history,
  and actions shown according to permission and state (return, replace,
  cancel, collect).
- **Printing** — A4 invoice (`orders/invoice/{id}`), POS ticket
  (`orders/pos-invoice/{id}`), collection receipt (`collection/invoice/{id}`);
  all forced to the document language. The seller block is
  `<x-issuer-party />`, the customer block `<x-customer-party>` with the
  customer **snapshot** taken at issue (`billedCustomer()`); line names/units
  also come from snapshots (`printedName()`, `printedUnit()`). Issue date is
  `created_at`.
- **Payment history** — `orders/transactions/{id}`. Every
  `OrderTransaction` records the cashier ("Encaissé par"), a `type`
  (`payment`, `refund`, `credit_in`, `credit_out`) and a positive amount.
- **Debt collection** — `orders/due/collection/{id}` adds a payment on an
  unpaid invoice through `Settlement::receive()`; refused on
  returned/cancelled/replaced invoices.
- **Invoice register** (`InvoiceRegisterController`) — current invoices vs
  replaced vs replacement invoices.

**Two status fields**:
- `orders.status` — boolean "fully paid" (`due <= 0`).
- `orders.state` (`OrderState`) — lifecycle: `completed`, `partially_returned`,
  `returned`, `cancelled`, `replaced`.

**Invariants**: `total = credited_total + paid + due`;
`paid = Σ signed transactions`.

---

## 8. Invoice corrections: returns, cancellation, replacement, credit notes

**Rule: an invoice is never edited or deleted.** `Order` throws if a document
column changes and on delete; `OrderProduct`, `OrderTransaction`,
`CreditNote(Item)`, `StockMovement`, `OrderStatusHistory`, `AuditLog` are
append-only (`App\Models\Concerns\AppendOnly`, plus optional MySQL triggers).
There is no PUT/PATCH/DELETE route for orders. Spec: `docs/RETURNS_SPEC.md`.

All corrections go through `App\Sales\InvoiceCorrectionService`:

| Operation | Allowed from | Effect |
|---|---|---|
| **Return** (`orders/{id}/return`, Blade + jQuery) | `completed`, `partially_returned` | Credit note `AV-2026-0001` for the returned quantities, valued on the **original line snapshot** (`Money::prorate()`). Each line is `restock` (`return_in` movement) or `write_off` (no stock movement, cost recorded as loss). State → `partially_returned` / `returned`. |
| **Cancel** (`orders/{id}/cancel`) | `completed` only | Credit note for every line, payments refunded. State → `cancelled`. |
| **Replace / exchange** (`orders/{id}/replace`, React `#order-correction`) | `completed`, `partially_returned` | Credit note for all remaining lines + a **new invoice** linked both ways (`replaces_order_id` ↔ `replaced_by_order_id`). Only the per-product difference moves stock (`exchange_in` / `exchange_out`). Money already paid is transferred (`credit_out` → `credit_in`); the difference is collected, left due or refunded. Changing a unit price needs `sale_override_price` (audited). |

- A credit first reduces `due`; only the surplus is refunded, by a method the
  cashier chooses.
- Every operation: one DB transaction, idempotent by `request_key`, writes
  `order_status_histories` (mandatory reason) and `audit_logs`.
- **Lock order everywhere**: original order → products by ascending id →
  number sequences (`avoir` before `facture`).
- **Credit notes screens**: `admin/credit-notes` (list, detail, print).
- Permissions: `sale_return`, `sale_cancel`, `sale_replace`, `sale_override_price`.
- Net sales = Σ invoices − Σ credit notes, **each at its own date**; reports
  never filter by state.

---

## 9. Tax (TVA) and money rounding

- **Prices are TTC**; TVA is per product (`products.tax_rate`, NULL = default
  20 %; allowed rates 20/14/10/7/0 in `config/tax.php`).
- `App\Sales\TaxCalculator` is the single line calculator for every invoice
  path: it spreads the global discount over lines (largest remainder), derives
  `tax = round(ttc × rate / (100 + rate))` and HT. Customer totals don't move.
- `TAX_ENABLED=false` → HT/TVA columns stay NULL and nothing is printed.
- Quotes, sales orders and delivery notes carry **no tax**; it appears when
  they become an invoice.
- `App\Support\Money` is the **only rounding rule**: integer cents,
  `allocate()`, `prorate()`, `taxInside()`, `taxOn()`.
- Display: `@money($x)` (Blade), `moneyHtml($x, false)` (DataTables cells),
  `money($x)` (plain text), `<Money>` / `formatMoney()` (React). The symbol goes
  once in a table header; all wrap in `<span class="q-money">` so Arabic shows
  "1 234,50 DH" correctly.

---

## 10. Products, catalogue and stock ledger

**Screens**: Produits › Liste / Nouveau / Importer / Catégories / Marques / Unités.

### Catalogue
- **Products**: name (auto unique `slug`), `sku` (also the barcode), category,
  brand, unit, sell price, discount (`fixed` / `percentage`), purchase price,
  TVA rate, expiry date, image, status. Validation via
  `StoreProductRequest` / `UpdateProductRequest`; images via `ValidImageType`
  (PNG/JPG/WebP, 2 MB).
- **Sell price** = `Product::discounted_price` — the single source of truth;
  never recompute a discount elsewhere.
- **Price history**: `ProductObserver` writes `product_price_histories`
  whenever price, discount, tax rate or purchase price really changes.
- **Brands, categories, units** — simple CRUD with DataTables.
- **Import**: Excel upload through `App\Imports\ProductsImport`;
  `?download-demo` returns the template (`DemoProductsExport`).
- **Bulk delete** on every list (see §19). Deleting a product is refused when
  it has real movements, write-offs, or is used in documents (RESTRICT FKs),
  with a message instead of a 500.
- **Expiry helpers**: "Expiré" badge and an "expired in stock" filter on the
  product list.

### Stock ledger
- `App\Stock\StockLedger::move()` is the **only** code that writes
  `products.quantity`; `Product` throws if `quantity` is changed any other way.
- Every change is a `stock_movements` row on a product locked `FOR UPDATE`.
  Types: `opening`, `purchase`, `purchase_adjust`, `sale`, `delivery_out`,
  `delivery_cancel`, `return_in`, `exchange_in`, `exchange_out`, `adjustment`,
  `write_off`.
- Invariant per product: `SUM(stock_movements.quantity) = products.quantity`.
- Creating a product = `opening` movement; editing quantity on the form =
  `adjustment`.
- **Valuation**: weighted average cost (`products.average_cost`), recomputed
  by purchase entries only. **Unknown cost is NULL, never 0** — margins become
  unknown rather than wrong. `App\Accounting\StockValuation` gives stock value
  at a date.

---

## 11. Stock write-offs (expired / damaged)

Spec: `docs/STOCK_WRITEOFF_SPEC.md`.

- **Declare**: product list → "Retirer du stock" → modal: reason
  (`WriteOffReason`: `expired`, `damaged`), integer quantity, mandatory motif.
  `POST products/{product}/write-off` → `StockWriteOffRequest` →
  `App\Stock\StockWriteOffService::writeOff()`.
- In one transaction: idempotency by `request_key`, lock the product, re-check
  stock, append `stock_write_offs` (snapshots, cost in cents or NULL), ledger
  `write_off` movement, audit `stock.write_off`.
- **Final**: no edit/delete/undo; correct with a positive adjustment.
- **History**: Produits › Retraits de stock (`stock-write-offs`), filters by
  type, product, text. Customer returns marked `write_off` do **not** appear
  here — they appear in the losses report as "Retour client".
- Permissions: `stock_write_off_create`, `stock_write_off_view`.

---

## 12. Purchases and supplier payments

**Screens**: Achats › Liste / Nouvel achat (React `#purchase`), purchase detail
`purchase/products/{id}`.

- **Entry**: supplier, lines (product, quantity, purchase price, sell price),
  tax, discount, shipping. Totals recomputed server-side in cents. Products can
  be created from inside the editor (reuses `StoreProductRequest`, forced to
  quantity 0 — stock enters once through the purchase).
- **Stock**: creation writes `purchase` movements; an edit writes
  `purchase_adjust` for the delta only, under product locks; negative stock is
  refused. Creation retries are de-duplicated by `request_key` + `request_hash`.
- **Supplier payments** (`PurchasePayment`) are independent of stock: initial,
  partial or later payments with date, method, reference and user; a payment
  can't exceed the balance. Statuses: unpaid, partially paid, paid.
- **Due date**: optional, entered directly or as a number of days; feeds
  reminders (§17).
- **Legacy purchases** (before supplier-payment tracking) are "À confirmer":
  their history is entered, then the balance explicitly confirmed
  (`purchase/{id}/reconcile`); until then they are excluded from payable /
  overdue totals.
- **Supplier history**: `suppliers/{id}/purchases` — purchases, known balance,
  overdue amounts, purchases awaiting confirmation.
- Dedicated lookups (`purchase/lookups/{type}`) let purchase-only roles work
  without product/supplier management rights.
- Permissions: `purchase_*`, `purchase_payment`.

---

## 13. Commercial documents: quotes, sales orders, delivery notes

**Screens**: Documents › Devis / Bons de commande / Bons de livraison
(`admin/documents/{key}`), editor React `#document-editor`.

One `documents` table + `document_items`; each type is a class extending
`AbstractDocumentType`, declared in **`config/documents.php`** — the only
extension point (routes, controller, views, editor, nav tab follow).

| | Quote (`devis`, DV) | Sales order (`commande`, BC) | Delivery note (`livraison`, BL) |
|---|---|---|---|
| Statuses | draft → sent → accepted / refused; cancelled | draft ⇄ confirmed; cancelled | draft → validated → invoiced; cancelled |
| Editable | draft, sent | draft | draft |
| Stock | none | none (BL drafts *allocate* order quantities) | leaves at **validation**, comes back if a validated BL is cancelled |
| Printing | any status | any status | only validated / invoiced (proof of delivery) |
| Extras | validity date (30 days), computed "Expiré" | client signature block | "Reçu par" block, print with or without prices, **transport** line |

**Conversions** (`config/documents.php`):

```
Quote (accepted)    → Sales order | Delivery note | Invoice (takes stock)
Sales order (confirmed) → Delivery note(s) (partial deliveries) | Invoice (takes stock)
Delivery note(s) (validated) → ONE invoice (stock already out)
```

- `DeliverSalesOrder` creates successive BL drafts from remaining quantities;
  the order stays confirmed. Active BLs block direct invoicing of the order.
  Linked BLs keep the order's customer, prices and snapshots.
- **Lifecycle only through `App\Documents\DocumentService`** (never
  `update(['status'=>…])`); stock via `StockMover` (locked, all-or-nothing);
  totals via `DocumentTotals`; numbers via `DocumentNumberGenerator`
  (`DV-2026-0001`, per type and year).
- **Transport** on a BL: optional amount + TVA rate (default 10 %); on
  invoicing it becomes a **service line** (`order_products.product_id` NULL,
  no stock, no share of the order discount).
- Invoices from documents print "Selon : BL-2026-0001, …".
- Customers and products used in documents can't be deleted.
- Permissions: `quote_*`, `sales_order_*`, `delivery_*`; converting also needs
  the target's create permission (`sale_create` for an invoice).

---

## 14. Customers and suppliers

**Customers** (Gestion › Personnes › Clients, plus POS modal):
- Three types (`CustomerType` enum): **personnel**, **professionnel**,
  **entreprise**. Type-dependent fields (company name, ICE, RC, IF, company
  phones, company address) are defined in `CustomerField` and enabled /
  required per type in `CustomerType` — forms, validation, POS modal and
  printed client block all read those enums.
- `name`/`phone`/`address` are always the contact person.
- Customer page shows their sales (`customers/orders/{id}`).
- Walk-in client id 1 is always `personnel`.

**Suppliers** (Gestion › Personnes › Fournisseurs): CRUD, purchase history and
balances; protected from deletion while referenced by purchases.

---

## 15. Expenses (Charges) and the monthly model

Spec: `docs/EXPENSES_SPEC.md`. Overheads never touch stock and are not purchases.

**Screens**: month view (`expenses?month=YYYY-MM&view=charged|paid`), new / edit
expense, expense page with attachment and payments, annual grid with XLSX/CSV
export, recurring templates, categories.

**Three dates, never interchangeable**:

| Column | Meaning | Used by |
|---|---|---|
| `expense_date` | date on the bill | display |
| `period_month` | accounting month (always the 1st) | "charged in" reports |
| `expense_payments.paid_at` | when money left | "paid / décaissé" reports |

- **Amounts**: typed HT or TTC (`input_mode` remembered); the stored
  HT/TVA/TTC triple is authoritative and isn't recomputed on an unrelated edit.
- **Statuses**: `to_fill`, `unpaid`, `partial`, `paid`, `cancelled`.
- **Writers**: `ExpenseService` (create/update/cancel — never delete),
  `ExpenseSettlement` (only writer of `paid_total`/status and append-only
  payments; a wrong payment is annulled by a `reversal` row with the same
  `paid_at`), `ExpenseTemplateGenerator` (recurring expenses, idempotent by
  `(template, month)`; variable bills generated at 0 as `to_fill`).
- **Rules**: one-per-month categories (e.g. Loyer) enforced by `MonthSlot`;
  same category + month + supplier only warns (`DuplicateExpenseDetector`);
  `MonthGuard::assertOpen()` hook for future month closing.
- **Aggregation**: only `App\Reports\ExpenseMonthlyReport`; cancelled expenses
  excluded from every total.
- Permissions: `expense_view/create/update/cancel/payment/generate`,
  `expense_template_manage`, `expense_category_manage`, `reports_expenses`.

---

## 16. Reports

Reports follow the **interface** language (not `document.locale`).

| Report | Route | Permission | Content |
|---|---|---|---|
| Sales summary | `sale/summery` | `reports_summary` | Totals over a period, net of credit notes |
| Sales detail | `sale/report` | `reports_sales` | Sales line by line, net of credit notes |
| Inventory | `inventory/report` | `reports_inventory` | Stock levels / values |
| Losses & best sellers | `product/report` | `reports_products` | `StockLossReport` (write-offs + non-restockable returns, valued, "incomplete value" when cost unknown) and `BestSellersReport` (net of credit notes, service lines excluded) |
| Top customers | `top-customers/report` | `reports_top_customers` | Net revenue per customer |
| Customer receivables | `receivables/report` | `reports_receivables` | Invoices with `due > 0` |
| Unpaid purchases | `payables/report` | `reports_payables` | Supplier balances, overdue (confirmed purchases only) |
| Expenses annual grid | `expenses/report` | `reports_expenses` | Category × month, charged or paid basis, export |

`App\Accounting\SalesAccounting` provides further read-only figures (net
sales, cost of sales, cash reconciliation) without a screen.

---

## 17. Notifications and reminders

Laravel database notifications, shown by the bell in the top bar
(`User::notificationBell()`), composed in the viewer's language.

| Notifier | Notification | Who receives | When |
|---|---|---|---|
| `App\Purchases\PurchaseDueNotifier` | `PurchaseDueSoon` | users with `purchase_payment` **and** `purchase_view` | J-2 and J-1 before a tracked purchase's due date, if a balance remains |
| `App\Sales\UnpaidSaleNotifier` | `SaleUnpaid` | users with `sale_view` and `sale_create` or `sale_update` | once per invoice still due 5 days after its date (`completed` / `partially_returned`) |

Triggers: scheduled commands (07:00 / 07:05) **and**, because the containers
run no cron, `runOncePerDay()` on the first admin page load of the day.
Idempotent. Screens: `notifications` (list), open one, mark all read.

---

## 18. Settings, users, roles and permissions

### Site settings (Gestion › Paramètres généraux)
Stored in `storage/app/site-settings.json` (`App\Support\SiteSettings`, locked
atomic write) over defaults in `config/system.php`; read with `readConfig()`.
Tabs:
- **Site info** — name, logo, favicon, icons.
- **Colours** — site colour overrides, contrast-validated (`SiteColors`),
  emitted as `--q-*` variables by `<x-site-colors />`.
- **Contacts** — address, phones, e-mail (printed on documents).
- **Site status** — `is_live`, `close_msg` (rich text, sanitised by
  `RichText`) — ⚠️ stored but not enforced; `debugbar_enabled`.
- **Invoice settings** — what appears on printed invoices.

Permissions: `website_settings`, `contact_settings`, `website_status_settings`,
`invoice_settings`. Maintenance helpers `GET /clear-all`, `GET /storage-link`
require login + `website_settings`.

### Users, roles, permissions
- **Users**: list, create, edit, suspend, delete (deletion refused when the
  user has sales; ⚠️ suspend/delete are GET routes).
- **Roles**: create, update, delete (GET), assign permissions per role. Seeded
  roles: `Admin` (all permissions), `cashier`, `sales_associate`.
- **Permissions**: list/create/update; delete is a DELETE route.

---

## 19. Cross-cutting systems

- **DataTables bulk actions** — a table with `data-bulk-url` gets checkboxes,
  select-all and an action bar from `public/js/maforgex-pos-table-actions.js`;
  even single deletes go through the `…/bulk-destroy` route, served by the
  `App\Trait\BulkDelete` trait. Those routes are declared **above** the
  `Route::resource` calls.
- **Internationalisation** — French is the pivot (the French sentence is the
  key); Arabic in `lang/ar.json` (Blade) and `lang/ar/js.php` (React, via
  `window.__MAFORGEX_LANG`). Interface language from session; documents always
  in `config('app.document_locale')` via `document.locale` middleware.
- **RTL** — `maforgex-pos-rtl.css` loads only for Arabic; amounts, phones,
  SKUs etc. stay LTR; IBM Plex Sans Arabic shares the Latin family name.
- **Design system** — "Forêt" (forest-green) palette; tokens in
  `public/css/maforgex-pos-tokens.css` are the only source of colour, radius
  and shadow; light/dark via `data-theme` on `<html>`; `--q-primary` (fill) vs
  `--q-primary-ink` (text); contrast checked in both themes; icons: Font Awesome
  solid for filled contexts, Tabler for line contexts; fonts self-hosted
  (offline terminals).
- **Audit trail** — `App\Support\AuditLogger` → `audit_logs` (sales
  corrections, price overrides, write-offs, expenses).
- **Uploads** — `App\Trait\FileHandler` (`uploader()` → `storage/app/public`,
  `uploadToPublic()` → `public/assets/images`), resized with intervention/image.
- **Global helpers** — `app/Helper.php` (`currency`, `money`, `readConfig`,
  `writeConfig`, `jsTranslations`, `imageRecover`, `demoUserCheck`, …).

---

## 20. Console commands and scheduling

| Command | Purpose | Schedule |
|---|---|---|
| `expenses:generate-monthly` | Create the month's recurring expenses | daily 06:10 |
| `purchases:notify-due` | Supplier due-date reminders | daily 07:00 |
| `sales:notify-unpaid` | Unpaid-invoice reminders | daily 07:05 |
| `maforgex:dev-db {status\|check\|create\|migrate\|fresh\|seed}` | Manage disposable dev/test databases | — |
| `maforgex:seed-profile {golden\|medium\|large}` | Seed realistic data volumes | — |
| `maforgex:verify` | Check money/stock invariants | — |
| `bluva:import` | Import the bluva.ma WooCommerce catalogue (categories, Bluva brand, products, images, site name/logo); re-runnable by SKU `BLUVA-<id>`; never touches stock or purchase price; `--dry-run`, `--no-images`, `--lang` | — |

No route ever calls Artisan for business work (only the two maintenance helpers).

---

## 21. Testing and tooling

- `php artisan test` (Feature / Unit suites); tests run against the `.env`
  database — use a throwaway schema.
- Sales-correction and related suites only run on `maforgex_test`:
  `docker exec -u www-data -e DB_DATABASE=maforgex_test maforgex-pos-app php artisan test`.
- `Reconciliation` and `Stress` suites refuse to run outside a
  `maforgex_dev*` / `maforgex_test*` database (`DatabaseGuard`); many Stress
  failures are deliberate proofs of known defects.
- `scripts/run-audit.sh` — rebuild, verify, run reconciliation + stress,
  fingerprint the protected DB.
- Formatting: `vendor/bin/pint`. No ESLint/stylelint.

---

## 22. Known gaps and documentation drift

### Open gaps (from `CLAUDE.md` / `ARCHITECTURE.md` §12)
- `AdminMiddleware` only checks login; any action missing its `abort_if` is
  open to every logged-in user (e.g. `RoleController@show`).
- User suspend/delete and role delete run on **GET** routes.
- `is_live` / `close_msg` are stored but no maintenance middleware enforces them.
- Loading `/admin/cart` (or `/admin`) empties the cart.
- Barcode field fires a request per typed character; no camera scanning, no
  barcode label printing; demo SKUs are UUIDs (not scannable).
- Dead code: `OrderProductController`, `components/Example.jsx`,
  `TestController` + `/test` route, `UserMiddleware`, unused `routes/api.php`;
  typo `CutomerSelect.jsx`; `loadash` in `package.json`.
- `public/assets/css/style.min.css` still imports Google Fonts.

### Where `ARCHITECTURE.md` is out of date
| ARCHITECTURE.md says | Current state |
|---|---|
| Two / three React islands | Four (document editor added) |
| Cart/Order/Report/Settings controllers unguarded (S1, S2, S6) | Guarded since 2026-09-30 per `CLAUDE.md` |
| `OrderController@store` not in a transaction (D1) | Transactional, through `InvoiceWriter` |
| Settings rewrite `config/system.php` | Stored in `storage/app/site-settings.json` |
| Dashboard at `/admin` | Dashboard removed; `/admin` → till |
| "Blueberry Jam" palette, sidebar | "Forêt" palette, horizontal top bar (`nav-map.php`) |
| Only product FormRequests, no tests | ~17 FormRequests; extensive Feature/Reconciliation/Stress suites |
