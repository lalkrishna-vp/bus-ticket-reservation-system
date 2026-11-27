import sqlite3
import customtkinter as ctk
from tkinter import ttk, messagebox
from datetime import date, timedelta

# Set modern dark/blue theme
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


# ================= DATABASE LAYER =================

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
            fare REAL NOT NULL,
            UNIQUE(source, destination)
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


def day(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


def add_sample_data():
    with get_conn() as conn:
        if conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0] > 0:
            return
        conn.executemany(
            "INSERT INTO routes (source, destination, fare) VALUES (?, ?, ?)",
            [
                ("Mysuru", "Bengaluru", 350),
                ("Mysuru", "Chennai", 850),
                ("Bengaluru", "Hyderabad", 950),
                ("Mysuru", "Kochi", 750),
            ],
        )
        conn.executemany(
            "INSERT INTO buses (bus_number, route_id, travel_date, departure_time, total_seats) VALUES (?, ?, ?, ?, ?)",
            [
                ("KA-09-F-1001", 1, day(1), "08:00 AM", 32),
                ("KA-09-F-1002", 1, day(1), "02:30 PM", 32),
                ("KA-09-F-2001", 2, day(1), "09:00 PM", 28),
                ("KA-01-F-3001", 3, day(2), "08:00 PM", 36),
                ("KL-13-F-4001", 4, day(1), "10:15 PM", 32),
            ],
        )


# ================= BACKEND QUERIES =================

def get_cities():
    with get_conn() as conn:
        sources = [r[0] for r in conn.execute("SELECT DISTINCT source FROM routes ORDER BY source").fetchall()]
        dests = [r[0] for r in conn.execute("SELECT DISTINCT destination FROM routes ORDER BY destination").fetchall()]
        dates = [r[0] for r in conn.execute("SELECT DISTINCT travel_date FROM buses ORDER BY travel_date").fetchall()]
    return sources, dests, dates


def get_all_routes():
    with get_conn() as conn:
        return conn.execute("SELECT route_id, source, destination, fare FROM routes ORDER BY route_id").fetchall()


def add_route(source, destination, fare):
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO routes (source, destination, fare) VALUES (?, ?, ?)",
                         (source.title(), destination.title(), float(fare)))
        return True, "Route added successfully."
    except sqlite3.IntegrityError:
        return False, "This route already exists."


def add_bus(bus_number, route_id, travel_date, dep_time, total_seats):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO buses (bus_number, route_id, travel_date, departure_time, total_seats) VALUES (?, ?, ?, ?, ?)",
            (bus_number.upper(), route_id, travel_date, dep_time, int(total_seats))
        )
    return True, "Bus scheduled successfully."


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
        bus = conn.execute("""
            SELECT b.total_seats, b.bus_number, r.source, r.destination, b.travel_date, b.departure_time, r.fare
            FROM buses b JOIN routes r ON b.route_id = r.route_id
            WHERE b.bus_id = ?
        """, (bus_id,)).fetchone()
        if bus is None:
            return False, "Bus not found.", None
        if not 1 <= seat_number <= bus[0]:
            return False, f"Seat must be between 1 and {bus[0]}.", None

        taken = conn.execute(
            "SELECT 1 FROM bookings WHERE bus_id = ? AND seat_number = ? AND status = 'BOOKED'",
            (bus_id, seat_number)).fetchone()
        if taken:
            return False, f"Seat {seat_number} is already taken.", None

        cur = conn.execute("INSERT INTO passengers (name, phone) VALUES (?, ?)", (name, phone))
        booking = conn.execute(
            "INSERT INTO bookings (bus_id, passenger_id, seat_number) VALUES (?, ?, ?)",
            (bus_id, cur.lastrowid, seat_number))

        ticket_info = {
            "booking_id": booking.lastrowid,
            "name": name,
            "phone": phone,
            "bus_number": bus[1],
            "route": f"{bus[2]} -> {bus[3]}",
            "date": bus[4],
            "time": bus[5],
            "seat": seat_number,
            "fare": bus[6],
        }
        return True, f"Seat {seat_number} booked successfully!", ticket_info


def cancel_booking(booking_id):
    with get_conn() as conn:
        booking = conn.execute(
            "SELECT status, seat_number FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
        if booking is None:
            return "Booking not found."
        if booking[0] == "CANCELLED":
            return "This booking is already cancelled."
        conn.execute("UPDATE bookings SET status = 'CANCELLED' WHERE booking_id = ?", (booking_id,))
        return f"Booking #{booking_id} cancelled. Seat {booking[1]} is now available."


def booked_seats(bus_id):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT seat_number FROM bookings WHERE bus_id = ? AND status = 'BOOKED'",
            (bus_id,)).fetchall()
    return {r[0] for r in rows}


def active_bookings():
    with get_conn() as conn:
        return conn.execute("""
            SELECT k.booking_id, p.name, p.phone, b.bus_number,
                   r.source || ' -> ' || r.destination, b.travel_date, k.seat_number, r.fare
            FROM bookings k
            JOIN passengers p ON k.passenger_id = p.passenger_id
            JOIN buses b ON k.bus_id = b.bus_id
            JOIN routes r ON b.route_id = r.route_id
            WHERE k.status = 'BOOKED'
            ORDER BY k.booking_id DESC
        """).fetchall()


def seats_report():
    with get_conn() as conn:
        return conn.execute("""
            SELECT b.bus_id, b.bus_number, r.source || ' -> ' || r.destination, b.travel_date, b.departure_time,
                   b.total_seats, b.total_seats - COUNT(k.booking_id) AS seats_left
            FROM buses b
            JOIN routes r ON b.route_id = r.route_id
            LEFT JOIN bookings k ON k.bus_id = b.bus_id AND k.status = 'BOOKED'
            GROUP BY b.bus_id
            ORDER BY b.travel_date, b.departure_time
        """).fetchall()


def revenue_report():
    with get_conn() as conn:
        return conn.execute("""
            SELECT r.source || ' -> ' || r.destination,
                   COUNT(k.booking_id) AS tickets_sold,
                   COALESCE(SUM(r.fare), 0) AS revenue
            FROM routes r
            LEFT JOIN buses b ON b.route_id = r.route_id
            LEFT JOIN bookings k ON k.bus_id = b.bus_id AND k.status = 'BOOKED'
            GROUP BY r.route_id
            ORDER BY revenue DESC
        """).fetchall()


# ================= UI HELPERS =================

def style_treeview():
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Treeview",
                    background="#2b2b2b",
                    foreground="white",
                    rowheight=30,
                    fieldbackground="#2b2b2b",
                    borderwidth=0,
                    font=("Segoe UI", 10))
    style.map("Treeview", background=[("selected", "#1f6aa5")])
    style.configure("Treeview.Heading",
                    background="#1f538d",
                    foreground="white",
                    relief="flat",
                    font=("Segoe UI", 10, "bold"))
    style.map("Treeview.Heading", background=[("active", "#14375e")])


def make_table(parent, columns, widths, height=8):
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    tree = ttk.Treeview(frame, columns=columns, show="headings", height=height)
    for col, width in zip(columns, widths):
        tree.heading(col, text=col)
        tree.column(col, width=width, anchor="center")
    scroll = ctk.CTkScrollbar(frame, orientation="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, tree


def fill_table(tree, rows):
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)


# ================= MAIN APPLICATION =================

class BusReservationApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Bus Ticket Reservation System")
        self.geometry("1120x740")
        self.minsize(1000, 680)
        style_treeview()

        self.selected_bus_id = None
        self.selected_bus_total = 0
        self.selected_seat = None

        # Layout: Sidebar (left) + Main View (right)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.build_sidebar()
        self.main_area = ctk.CTkFrame(self, corner_radius=12)
        self.main_area.grid(row=0, column=1, padx=15, pady=15, sticky="nsew")
        self.main_area.grid_rowconfigure(0, weight=1)
        self.main_area.grid_columnconfigure(0, weight=1)

        self.pages = {}
        for name in ("book", "cancel", "seats", "revenue", "admin"):
            frame = ctk.CTkFrame(self.main_area, fg_color="transparent")
            frame.grid(row=0, column=0, sticky="nsew", padx=15, pady=15)
            self.pages[name] = frame

        self.build_book_page(self.pages["book"])
        self.build_cancel_page(self.pages["cancel"])
        self.build_seats_page(self.pages["seats"])
        self.build_revenue_page(self.pages["revenue"])
        self.build_admin_page(self.pages["admin"])

        self.show_page("book")
        self.search_buses_ui()

    def build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=210, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_rowconfigure(7, weight=1)

        ctk.CTkLabel(sidebar, text="🚌 SwiftBus", font=("Segoe UI", 22, "bold")).grid(
            row=0, column=0, padx=20, pady=(25, 5))
        ctk.CTkLabel(sidebar, text="Reservation Portal", font=("Segoe UI", 12), text_color="gray").grid(
            row=1, column=0, padx=20, pady=(0, 25))

        nav_items = [
            ("🎫  Search & Book", "book"),
            ("❌  Cancel Ticket", "cancel"),
            ("💺  Seat Availability", "seats"),
            ("📊  Route Revenue", "revenue"),
            ("⚙️  Operator Admin", "admin"),
        ]
        self.nav_buttons = {}
        for idx, (label, key) in enumerate(nav_items, start=2):
            btn = ctk.CTkButton(
                sidebar, text=label, anchor="w", height=40, corner_radius=8,
                fg_color="transparent", text_color=("gray10", "gray90"),
                hover_color=("gray70", "gray30"), font=("Segoe UI", 13, "bold"),
                command=lambda k=key: self.show_page(k)
            )
            btn.grid(row=idx, column=0, padx=14, pady=5, sticky="ew")
            self.nav_buttons[key] = btn

        # Appearance mode switch at bottom
        ctk.CTkLabel(sidebar, text="Theme Mode", font=("Segoe UI", 11), text_color="gray").grid(
            row=8, column=0, padx=20, pady=(10, 0))
        theme_menu = ctk.CTkOptionMenu(sidebar, values=["Dark", "Light"], command=ctk.set_appearance_mode)
        theme_menu.grid(row=9, column=0, padx=20, pady=(5, 20))

    def show_page(self, page_key):
        for key, btn in self.nav_buttons.items():
            btn.configure(fg_color="#1f6aa5" if key == page_key else "transparent")
        self.pages[page_key].tkraise()
        self.refresh_all_tables()

    # ---------- PAGE 1: SEARCH & BOOK ----------
    def build_book_page(self, parent):
        parent.grid_columnconfigure(0, weight=3)
        parent.grid_columnconfigure(1, weight=2)
        parent.grid_rowconfigure(1, weight=1)

        # Top Search Bar
        search_bar = ctk.CTkFrame(parent)
        search_bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        sources, dests, dates = get_cities()
        self.src_var = ctk.StringVar(value=sources[0] if sources else "Mysuru")
        self.dst_var = ctk.StringVar(value=dests[0] if dests else "Bengaluru")
        self.date_var = ctk.StringVar(value=dates[0] if dates else day(1))

        ctk.CTkLabel(search_bar, text="From:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=(15, 5), pady=12)
        self.src_box = ctk.CTkComboBox(search_bar, variable=self.src_var, values=sources, width=140)
        self.src_box.pack(side="left", padx=5)

        ctk.CTkLabel(search_bar, text="To:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=(15, 5))
        self.dst_box = ctk.CTkComboBox(search_bar, variable=self.dst_var, values=dests, width=140)
        self.dst_box.pack(side="left", padx=5)

        ctk.CTkLabel(search_bar, text="Date:", font=("Segoe UI", 12, "bold")).pack(side="left", padx=(15, 5))
        self.date_box = ctk.CTkComboBox(search_bar, variable=self.date_var, values=dates, width=130)
        self.date_box.pack(side="left", padx=5)

        ctk.CTkButton(search_bar, text="Search Buses", width=120, command=self.search_buses_ui).pack(
            side="left", padx=15)

        # Left Panel: Bus Results + Passenger Form
        left_panel = ctk.CTkFrame(parent, fg_color="transparent")
        left_panel.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left_panel, text="Available Buses (Click a row to select)",
                     font=("Segoe UI", 13, "bold")).grid(row=0, column=0, sticky="w", pady=(0, 5))

        table_frame, self.bus_tree = make_table(
            left_panel, ("ID", "Bus No.", "Departure", "Fare (₹)", "Seats Left"),
            (45, 125, 100, 90, 95), height=7)
        table_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 12))
        self.bus_tree.bind("<<TreeviewSelect>>", self.on_bus_select)

        # Passenger Booking Card
        form_card = ctk.CTkFrame(left_panel)
        form_card.grid(row=2, column=0, sticky="ew")
        ctk.CTkLabel(form_card, text="Passenger Booking Details",
                     font=("Segoe UI", 14, "bold")).grid(row=0, column=0, columnspan=2, padx=15, pady=(12, 8), sticky="w")

        self.name_var = ctk.StringVar()
        self.phone_var = ctk.StringVar()

        ctk.CTkLabel(form_card, text="Full Name:").grid(row=1, column=0, padx=15, pady=6, sticky="w")
        ctk.CTkEntry(form_card, textvariable=self.name_var, placeholder_text="Enter passenger name", width=240).grid(
            row=1, column=1, padx=15, pady=6, sticky="ew")

        ctk.CTkLabel(form_card, text="Phone (10 digits):").grid(row=2, column=0, padx=15, pady=6, sticky="w")
        ctk.CTkEntry(form_card, textvariable=self.phone_var, placeholder_text="9876543210", width=240).grid(
            row=2, column=1, padx=15, pady=6, sticky="ew")

        self.selected_seat_lbl = ctk.CTkLabel(form_card, text="Selected Seat: None",
                                              font=("Segoe UI", 13, "bold"), text_color="#64b5f6")
        self.selected_seat_lbl.grid(row=3, column=0, padx=15, pady=12, sticky="w")

        ctk.CTkButton(form_card, text="Confirm & Book Ticket", height=38, fg_color="#2e7d32",
                      hover_color="#1b5e20", font=("Segoe UI", 13, "bold"),
                      command=self.confirm_booking).grid(row=3, column=1, padx=15, pady=12, sticky="e")

        # Right Panel: Realistic 2x2 Bus Cabin Seat Map
        right_panel = ctk.CTkFrame(parent)
        right_panel.grid(row=1, column=1, sticky="nsew")
        right_panel.grid_rowconfigure(2, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(right_panel, text="Select Your Seat", font=("Segoe UI", 14, "bold")).grid(
            row=0, column=0, pady=(12, 4))

        # Legend
        legend = ctk.CTkFrame(right_panel, fg_color="transparent")
        legend.grid(row=1, column=0, pady=(0, 8))
        for color, text in [("#2e7d32", "Free"), ("#c62828", "Booked"), ("#1565c0", "Selected")]:
            box = ctk.CTkLabel(legend, text="  ", fg_color=color, corner_radius=4, width=18, height=18)
            box.pack(side="left", padx=(8, 4))
            ctk.CTkLabel(legend, text=text, font=("Segoe UI", 11)).pack(side="left", padx=(0, 6))

        self.seat_scroll = ctk.CTkScrollableFrame(right_panel, label_text="FRONT  |  DRIVER 🛞")
        self.seat_scroll.grid(row=2, column=0, padx=15, pady=(0, 15), sticky="nsew")

    def search_buses_ui(self, keep_bus_id=None):
        src = self.src_var.get().strip()
        dst = self.dst_var.get().strip()
        dt = self.date_var.get().strip()
        buses = search_buses(src, dst, dt)
        rows = [(b[0], b[1], b[2], f"₹{b[3]:.0f}", f"{b[5]} / {b[4]}") for b in buses]
        fill_table(self.bus_tree, rows)

        self.selected_bus_id = None
        self.selected_seat = None
        self.selected_seat_lbl.configure(text="Selected Seat: None")
        self.render_bus_cabin()

        if keep_bus_id:
            for item in self.bus_tree.get_children():
                if int(self.bus_tree.item(item, "values")[0]) == keep_bus_id:
                    self.bus_tree.selection_set(item)
                    self.on_bus_select()

    def on_bus_select(self, _event=None):
        sel = self.bus_tree.selection()
        if not sel:
            return
        vals = self.bus_tree.item(sel[0], "values")
        self.selected_bus_id = int(vals[0])
        self.selected_bus_total = int(vals[4].split("/")[1].strip())
        self.selected_seat = None
        self.selected_seat_lbl.configure(text="Selected Seat: None")
        self.render_bus_cabin()

    def render_bus_cabin(self):
        for w in self.seat_scroll.winfo_children():
            w.destroy()
        if self.selected_bus_id is None:
            ctk.CTkLabel(self.seat_scroll, text="Select a bus on the left\nto view seat layout.",
                         text_color="gray").pack(pady=40)
            return

        taken = booked_seats(self.selected_bus_id)
        # 2x2 Layout with Aisle in column 2
        for seat in range(1, self.selected_bus_total + 1):
            row_idx = (seat - 1) // 4
            pos_in_row = (seat - 1) % 4
            col_idx = pos_in_row if pos_in_row < 2 else pos_in_row + 1  # leaves col 2 empty as aisle

            if seat in taken:
                fg, hover, state = "#c62828", "#c62828", "disabled"
            elif seat == self.selected_seat:
                fg, hover, state = "#1565c0", "#0d47a1", "normal"
            else:
                fg, hover, state = "#2e7d32", "#1b5e20", "normal"

            btn = ctk.CTkButton(
                self.seat_scroll, text=f"{seat:02d}", width=52, height=38,
                fg_color=fg, hover_color=hover, state=state,
                font=("Segoe UI", 12, "bold"),
                command=lambda s=seat: self.pick_seat(s)
            )
            btn.grid(row=row_idx, column=col_idx, padx=5, pady=5)

        # Aisle spacer
        ctk.CTkLabel(self.seat_scroll, text="   ", width=25).grid(row=0, column=2)

    def pick_seat(self, seat):
        self.selected_seat = seat
        self.selected_seat_lbl.configure(text=f"Selected Seat: #{seat:02d}")
        self.render_bus_cabin()

    def confirm_booking(self):
        if self.selected_bus_id is None:
            messagebox.showwarning("Select Bus", "Please select a bus first.")
            return
        if self.selected_seat is None:
            messagebox.showwarning("Select Seat", "Please click an available green seat.")
            return
        name = self.name_var.get().strip()
        phone = self.phone_var.get().strip()
        if not name:
            messagebox.showwarning("Missing Name", "Please enter passenger name.")
            return
        if not (phone.isdigit() and len(phone) == 10):
            messagebox.showwarning("Invalid Phone", "Enter a valid 10-digit mobile number.")
            return

        ok, msg, ticket = book_seat(self.selected_bus_id, name, phone, self.selected_seat)
        if ok:
            self.name_var.set("")
            self.phone_var.set("")
            self.show_ticket_popup(ticket)
            self.search_buses_ui(keep_bus_id=self.selected_bus_id)
            self.refresh_all_tables()
        else:
            messagebox.showerror("Booking Failed", msg)

    def show_ticket_popup(self, t):
        popup = ctk.CTkToplevel(self)
        popup.title("E-Ticket Confirmed")
        popup.geometry("380x360")
        popup.grab_set()

        receipt = (
            f"==============================\n"
            f"     SWIFTBUS E-TICKET\n"
            f"==============================\n"
            f"Booking ID : #{t['booking_id']}\n"
            f"Passenger  : {t['name']}\n"
            f"Phone      : {t['phone']}\n"
            f"------------------------------\n"
            f"Bus Number : {t['bus_number']}\n"
            f"Route      : {t['route']}\n"
            f"Date & Time: {t['date']} at {t['time']}\n"
            f"Seat No.   : {t['seat']:02d}\n"
            f"Total Fare : Rs. {t['fare']:.0f}\n"
            f"Status     : CONFIRMED\n"
            f"=============================="
        )
        ctk.CTkLabel(popup, text="✅ Ticket Booked!", font=("Segoe UI", 18, "bold"), text_color="#4caf50").pack(
            pady=(15, 5))
        box = ctk.CTkTextbox(popup, width=330, height=220, font=("Consolas", 12))
        box.pack(pady=8)
        box.insert("1.0", receipt)
        box.configure(state="disabled")

        def save_txt():
            filename = f"Ticket_{t['booking_id']}.txt"
            with open(filename, "w") as f:
                f.write(receipt)
            messagebox.showinfo("Saved", f"Ticket saved as {filename}", parent=popup)

        ctk.CTkButton(popup, text="Download Receipt (.txt)", command=save_txt).pack(pady=6)

    # ---------- PAGE 2: CANCEL BOOKING ----------
    def build_cancel_page(self, parent):
        ctk.CTkLabel(parent, text="Active Bookings — Select a ticket to cancel",
                     font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 10))
        frame, self.booking_tree = make_table(
            parent, ("Booking ID", "Passenger", "Phone", "Bus", "Route", "Date", "Seat", "Fare"),
            (85, 140, 105, 110, 190, 95, 60, 75), height=14)
        frame.pack(fill="both", expand=True, pady=5)

        ctk.CTkButton(parent, text="Cancel Selected Booking", height=40, fg_color="#c62828",
                      hover_color="#8e0000", font=("Segoe UI", 13, "bold"),
                      command=self.cancel_selected_ui).pack(pady=12)

    def cancel_selected_ui(self):
        sel = self.booking_tree.selection()
        if not sel:
            messagebox.showwarning("No Selection", "Select a booking row first.")
            return
        b_id = int(self.booking_tree.item(sel[0], "values")[0])
        if messagebox.askyesno("Confirm Cancellation", f"Are you sure you want to cancel Booking #{b_id}?"):
            msg = cancel_booking(b_id)
            messagebox.showinfo("Cancelled", msg)
            self.refresh_all_tables()
            if self.selected_bus_id:
                self.search_buses_ui(keep_bus_id=self.selected_bus_id)

    # ---------- PAGE 3: SEATS REPORT ----------
    def build_seats_page(self, parent):
        ctk.CTkLabel(parent, text="Live Bus Seat Availability Report",
                     font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 10))
        frame, self.seats_tree = make_table(
            parent, ("Bus ID", "Bus Number", "Route", "Travel Date", "Time", "Available / Total"),
            (70, 130, 230, 110, 100, 140), height=16)
        frame.pack(fill="both", expand=True)

    # ---------- PAGE 4: REVENUE REPORT ----------
    def build_revenue_page(self, parent):
        ctk.CTkLabel(parent, text="Route-Wise Ticket Sales & Revenue",
                     font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 10))
        frame, self.revenue_tree = make_table(
            parent, ("Route", "Tickets Sold", "Total Revenue"), (320, 160, 180), height=12)
        frame.pack(fill="both", expand=True)

        self.total_rev_card = ctk.CTkFrame(parent)
        self.total_rev_card.pack(fill="x", pady=12)
        self.total_rev_lbl = ctk.CTkLabel(self.total_rev_card, text="Total Revenue: ₹0",
                                          font=("Segoe UI", 16, "bold"), text_color="#4caf50")
        self.total_rev_lbl.pack(pady=14)

    # ---------- PAGE 5: OPERATOR ADMIN ----------
    def build_admin_page(self, parent):
        parent.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(parent, text="Operator Fleet & Route Management",
                     font=("Segoe UI", 16, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        # Add Route Card
        r_card = ctk.CTkFrame(parent)
        r_card.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        ctk.CTkLabel(r_card, text="Add New Route", font=("Segoe UI", 14, "bold")).pack(pady=12)
        self.new_src = ctk.CTkEntry(r_card, placeholder_text="Source City (e.g., Mysuru)", width=240)
        self.new_src.pack(pady=6)
        self.new_dst = ctk.CTkEntry(r_card, placeholder_text="Destination City (e.g., Ooty)", width=240)
        self.new_dst.pack(pady=6)
        self.new_fare = ctk.CTkEntry(r_card, placeholder_text="Ticket Fare in ₹ (e.g., 450)", width=240)
        self.new_fare.pack(pady=6)
        ctk.CTkButton(r_card, text="Save Route", command=self.save_route_ui).pack(pady=14)

        # Add Bus Card
        b_card = ctk.CTkFrame(parent)
        b_card.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        ctk.CTkLabel(b_card, text="Schedule New Bus", font=("Segoe UI", 14, "bold")).pack(pady=12)
        self.new_bus_no = ctk.CTkEntry(b_card, placeholder_text="Bus Number (e.g., KA-09-F-5555)", width=240)
        self.new_bus_no.pack(pady=6)
        self.route_menu = ctk.CTkOptionMenu(b_card, values=["1: Mysuru -> Bengaluru"], width=240)
        self.route_menu.pack(pady=6)
        self.new_bus_date = ctk.CTkEntry(b_card, placeholder_text=f"Date (e.g., {day(1)})", width=240)
        self.new_bus_date.pack(pady=6)
        self.new_bus_time = ctk.CTkEntry(b_card, placeholder_text="Time (e.g., 07:30 AM)", width=240)
        self.new_bus_time.pack(pady=6)
        self.new_bus_seats = ctk.CTkEntry(b_card, placeholder_text="Total Seats (e.g., 32)", width=240)
        self.new_bus_seats.pack(pady=6)
        ctk.CTkButton(b_card, text="Schedule Bus", command=self.save_bus_ui).pack(pady=14)

    def save_route_ui(self):
        src, dst, fare = self.new_src.get().strip(), self.new_dst.get().strip(), self.new_fare.get().strip()
        if not src or not dst or not fare.isdigit():
            messagebox.showwarning("Invalid Input", "Enter valid cities and numeric fare.")
            return
        ok, msg = add_route(src, dst, fare)
        messagebox.showinfo("Route", msg)
        if ok:
            self.new_src.delete(0, "end")
            self.new_dst.delete(0, "end")
            self.new_fare.delete(0, "end")
            self.refresh_all_tables()

    def save_bus_ui(self):
        bno = self.new_bus_no.get().strip()
        r_str = self.route_menu.get()
        dt = self.new_bus_date.get().strip()
        tm = self.new_bus_time.get().strip()
        seats = self.new_bus_seats.get().strip()
        if not (bno and r_str and dt and tm and seats.isdigit()):
            messagebox.showwarning("Invalid Input", "Fill in all bus details properly.")
            return
        route_id = int(r_str.split(":")[0])
        ok, msg = add_bus(bno, route_id, dt, tm, seats)
        messagebox.showinfo("Bus Scheduled", msg)
        if ok:
            for entry in (self.new_bus_no, self.new_bus_date, self.new_bus_time, self.new_bus_seats):
                entry.delete(0, "end")
            self.refresh_all_tables()

    # ---------- REFRESH ALL DATA ----------
    def refresh_all_tables(self):
        fill_table(self.booking_tree, [
            (r[0], r[1], r[2], r[3], r[4], r[5], f"{r[6]:02d}", f"₹{r[7]:.0f}")
            for r in active_bookings()
        ])
        fill_table(self.seats_tree, [
            (r[0], r[1], r[2], r[3], r[4], f"{r[6]} / {r[5]}")
            for r in seats_report()
        ])
        rev = revenue_report()
        fill_table(self.revenue_tree, [(r[0], r[1], f"₹{r[2]:.0f}") for r in rev])
        self.total_rev_lbl.configure(text=f"Total System Revenue: ₹{sum(r[2] for r in rev):,.0f}")

        # Update dropdown values dynamically
        sources, dests, dates = get_cities()
        self.src_box.configure(values=sources)
        self.dst_box.configure(values=dests)
        self.date_box.configure(values=dates)
        routes = get_all_routes()
        if routes:
            self.route_menu.configure(values=[f"{r[0]}: {r[1]} -> {r[2]}" for r in routes])


if __name__ == "__main__":
    create_tables()
    add_sample_data()
    app = BusReservationApp()
    app.mainloop()