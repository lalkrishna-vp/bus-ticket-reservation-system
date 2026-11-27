# Bus Ticket Reservation System

A Python and SQLite project that manages routes, buses and ticket bookings.

## Features
- Search buses by route and date
- Book a seat (a seat that is already taken cannot be booked again)
- Cancel a booking (the seat becomes available again)
- Seats available for each bus
- Tickets sold and revenue for each route

## Database tables
`routes`, `buses`, `passengers`, `bookings`

Double booking is prevented in two ways: a check in the code, and a unique
database index on (bus_id, seat_number) for active bookings.

## How to run
1. Install Python 3
2. Run `python bus_system.py`
3. Use the menu

## Tech
Python 3, SQLite (sqlite3 module)