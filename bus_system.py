import sqlite3
from datetime import datetime


def get_conn():
    conn = sqlite3.connect("bus.db")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS routes (
            route_id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            fare REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS buses (
            bus_id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_number TEXT NOT NULL,
            route_id INTEGER NOT NULL REFERENCES routes(route_id),
            travel_date TEXT NOT NULL,
            departure_time TEXT NOT NULL,
            total_seats INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS passengers (
            passenger_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT
        );
        CREATE TABLE IF NOT EXISTS bookings (
            booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id INTEGER NOT NULL REFERENCES buses(bus_id),
            passenger_id INTEGER NOT NULL REFERENCES passengers(passenger_id),
            seat_number INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'BOOKED',
            booked_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uniq_active_seat
            ON bookings(bus_id, seat_number) WHERE status = 'BOOKED';
        """)


def add_sample_data():
    with get_conn() as conn:
        if conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0] > 0:
            return  # already added
        conn.executemany(
            "INSERT INTO routes (source, destination, fare) VALUES (?, ?, ?)",
            [("Mysuru", "Bengaluru", 350), ("Mysuru", "Chennai", 800), ("Bengaluru", "Hyderabad", 900)],
        )
        conn.executemany(
            "INSERT INTO buses (bus_number, route_id, travel_date, departure_time, total_seats) VALUES (?, ?, ?, ?, ?)",
            [
                ("KA-09-1001", 1, "2026-11-25", "08:00", 40),
                ("KA-09-1002", 1, "2026-11-25", "14:30", 40),
                ("KA-09-2001", 2, "2026-11-26", "21:00", 30),
                ("KA-01-3001", 3, "2026-11-27", "20:00", 36),
            ],
        )


# ---------- Core features ----------

def search_buses(source, destination, travel_date):
    with get_conn() as conn:
        return conn.execute("""
            SELECT b.bus_id, b.bus_number, b.departure_time, r.fare, b.total_seats,
                   b.total_seats - (SELECT COUNT(*) FROM bookings k
                                    WHERE k.bus_id = b.bus_id AND k.status = 'BOOKED') AS seats_left
            FROM buses b JOIN routes r ON b.route_id = r.route_id
            WHERE r.source = ? AND r.destination = ? AND b.travel_date = ?
            ORDER BY b.departure_time
        """, (source, destination, travel_date)).fetchall()


def book_seat(bus_id, name, phone, seat_number):
    with get_conn() as conn:
        bus = conn.execute("SELECT total_seats FROM buses WHERE bus_id = ?", (bus_id,)).fetchone()
        if bus is None:
            return "Bus not found."
        if not 1 <= seat_number <= bus[0]:
            return f"Seat must be between 1 and {bus[0]}."
        taken = conn.execute(
            "SELECT 1 FROM bookings WHERE bus_id = ? AND seat_number = ? AND status = 'BOOKED'",
            (bus_id, seat_number)).fetchone()
        if taken:
            return f"Seat {seat_number} is already taken."
        cur = conn.execute("INSERT INTO passengers (name, phone) VALUES (?, ?)", (name, phone))
        booking = conn.execute(
            "INSERT INTO bookings (bus_id, passenger_id, seat_number) VALUES (?, ?, ?)",
            (bus_id, cur.lastrowid, seat_number))
        return f"Booked seat {seat_number} for {name}. Booking ID: {booking.lastrowid}"


def cancel_booking(booking_id):
    with get_conn() as conn:
        booking = conn.execute(
            "SELECT status, seat_number FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
        if booking is None:
            return "Booking not found."
        if booking[0] == "CANCELLED":
            return "This booking is already cancelled."
        conn.execute("UPDATE bookings SET status = 'CANCELLED' WHERE booking_id = ?", (booking_id,))
        return f"Booking {booking_id} cancelled. Seat {booking[1]} is free again."


# ---------- Reports ----------

def seats_report():
    """Seats available for every bus."""
    with get_conn() as conn:
        return conn.execute("""
            SELECT b.bus_id, b.bus_number, r.source, r.destination, b.travel_date,
                   b.total_seats, b.total_seats - COUNT(k.booking_id) AS seats_left
            FROM buses b
            JOIN routes r ON b.route_id = r.route_id
            LEFT JOIN bookings k ON k.bus_id = b.bus_id AND k.status = 'BOOKED'
            GROUP BY b.bus_id
            ORDER BY b.travel_date, b.departure_time
        """).fetchall()


def booked_seats(bus_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT seat_number FROM bookings WHERE bus_id = ? AND status = 'BOOKED' ORDER BY seat_number",
            (bus_id,)).fetchall()
    return [r[0] for r in rows]


def revenue_report():
    """Tickets sold and revenue for each route (cancelled bookings are not counted)."""
    with get_conn() as conn:
        return conn.execute("""
            SELECT r.source, r.destination,
                   COUNT(k.booking_id) AS tickets_sold,
                   SUM(CASE WHEN k.booking_id IS NOT NULL THEN r.fare ELSE 0 END) AS revenue
            FROM routes r
            LEFT JOIN buses b ON b.route_id = r.route_id
            LEFT JOIN bookings k ON k.bus_id = b.bus_id AND k.status = 'BOOKED'
            GROUP BY r.route_id
            ORDER BY r.route_id
        """).fetchall()


# ---------- Menu (input and display) ----------

def ask_int(prompt):
    while True:
        try:
            return int(input(prompt))
        except ValueError:
            print("Please enter a number.")


def ask_text(prompt):
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("This cannot be empty.")


def ask_date(prompt):
    while True:
        value = input(prompt).strip()
        try:
            datetime.strptime(value, "%Y-%m-%d")
            return value
        except ValueError:
            print("Use the format YYYY-MM-DD, for example 2026-11-25.")


def menu_search():
    source = ask_text("From: ").title()
    destination = ask_text("To: ").title()
    travel_date = ask_date("Date (YYYY-MM-DD): ")
    buses = search_buses(source, destination, travel_date)
    if not buses:
        print("No buses found for that route and date.")
        return
    print(f"\n{'ID':<4}{'Bus':<13}{'Time':<8}{'Fare':<8}{'Seats left'}")
    for bus_id, number, time, fare, total, left in buses:
        print(f"{bus_id:<4}{number:<13}{time:<8}{fare:<8.0f}{left}/{total}")


def menu_book():
    bus_id = ask_int("Bus ID: ")
    taken = booked_seats(bus_id)
    if taken:
        print("Already taken seats:", ", ".join(map(str, taken)))
    name = ask_text("Passenger name: ")
    phone = ask_text("Phone: ")
    seat = ask_int("Seat number: ")
    print(book_seat(bus_id, name, phone, seat))


def menu_cancel():
    print(cancel_booking(ask_int("Booking ID: ")))


def menu_seats():
    print(f"\n{'ID':<4}{'Bus':<13}{'Route':<24}{'Date':<12}{'Seats left'}")
    for bus_id, number, src, dst, date, total, left in seats_report():
        print(f"{bus_id:<4}{number:<13}{src + ' -> ' + dst:<24}{date:<12}{left}/{total}")


def menu_revenue():
    print(f"\n{'Route':<28}{'Tickets':<10}{'Revenue'}")
    total_revenue = 0
    for src, dst, tickets, revenue in revenue_report():
        print(f"{src + ' -> ' + dst:<28}{tickets:<10}Rs. {revenue:.0f}")
        total_revenue += revenue
    print(f"{'Total':<38}Rs. {total_revenue:.0f}")


def main():
    create_tables()
    add_sample_data()
    actions = {
        "1": menu_search,
        "2": menu_book,
        "3": menu_cancel,
        "4": menu_seats,
        "5": menu_revenue,
    }
    while True:
        print("\n=== Bus Ticket Reservation System ===")
        print("1. Search buses")
        print("2. Book a seat")
        print("3. Cancel a booking")
        print("4. Seats available")
        print("5. Revenue per route")
        print("6. Exit")
        choice = input("Choose an option: ").strip()
        if choice == "6":
            print("Goodbye!")
            break
        action = actions.get(choice)
        if action:
            action()
        else:
            print("Invalid option, choose 1-6.")


if __name__ == "__main__":
    main()