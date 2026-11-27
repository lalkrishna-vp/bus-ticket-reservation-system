# 🚌 SwiftBus — Bus Ticket Reservation System

A desktop **Bus Ticket Reservation System** built with **Python**, **CustomTkinter**, and **SQLite3**. Designed for bus operators and passengers to search schedules, visually select seats on a 2×2 cabin layout, generate downloadable e-tickets, manage cancellations, and track live seat availability and route-wise revenue.

---

## 📋 Problem Statement

A bus operator requires a database-backed system to manage routes, bus schedules, and ticket bookings. Passengers must be able to search buses by route and travel date, book available seats, and cancel existing bookings. The system must strictly prevent double-booking an occupied seat while providing real-time reports on remaining seat availability and total revenue per route.

---

## ✨ Key Features

* **Dynamic Route & Schedule Search:** Search buses using dropdowns populated directly from active database routes and travel dates.
* **Interactive 2×2 Bus Cabin Seat Map:** Visual cabin layout featuring a center aisle and color-coded seats:
  * 🟩 **Green:** Available seat
  * 🟥 **Red:** Already booked (disabled)
  * 🟦 **Blue:** Currently selected seat
* **Double-Booking Prevention:** Enforced both in the UI and at the SQLite database engine level using a partial unique index (`WHERE status = 'BOOKED'`).
* **Digital E-Ticket Generation:** Displays a formatted booking receipt upon confirmation with a one-click `.txt` receipt download.
* **Ticket Cancellation & Soft Deletes:** Cancelling an active booking immediately frees the seat for future passengers while retaining the cancelled record for audit history.
* **Real-Time Operational Reports:**
  * **Seat Availability Report:** Live view of remaining vs. total capacity across all scheduled buses.
  * **Route Revenue Report:** Automated calculation of tickets sold and total revenue per route.
* **Operator Admin Panel:** Add new routes and schedule new buses directly through the GUI without touching SQL manually.
* **Dark & Light Theme Support:** Built-in appearance switcher in the sidebar.

---

## 🗄️ Database Schema (3NF Normalized)

The application uses an embedded SQLite database (`bus.db`) normalized to Third Normal Form (3NF) with foreign key constraints enabled:

| Table | Columns | Description |
| :--- | :--- | :--- |
| **`routes`** | `route_id` (PK), `source`, `destination`, `fare` | Stores unique origin–destination pairs and ticket fares. |
| **`buses`** | `bus_id` (PK), `bus_number`, `route_id` (FK), `travel_date`, `departure_time`, `total_seats` | Stores bus schedules linked to specific routes. |
| **`passengers`** | `passenger_id` (PK), `name`, `phone` | Stores passenger names and 10-digit contact numbers. |
| **`bookings`** | `booking_id` (PK), `bus_id` (FK), `passenger_id` (FK), `seat_number`, `status`, `booked_at` | Stores ticket bookings (`BOOKED` / `CANCELLED`) and timestamps. |

### Key Database Constraint
```sql
CREATE UNIQUE INDEX IF NOT EXISTS uniq_active_seat
ON bookings(bus_id, seat_number) WHERE status = 'BOOKED';
