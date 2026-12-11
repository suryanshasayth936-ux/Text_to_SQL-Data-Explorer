import random
import sqlite3
from datetime import date, timedelta

NUM_SALES = 400
RANDOM_SEED = 42  # fixed seed so every run creates exactly the same data
REGIONS = ["North", "South", "East", "West"]
START_DATE = date(2025, 1, 1)
END_DATE = date(2025, 12, 31)

# 15 products across 3 categories: (product_id, product_name, category, unit_price)
PRODUCTS = [
    (1, "Laptop Pro 14", "Electronics", 1200.00),
    (2, "Wireless Mouse", "Electronics", 25.00),
    (3, "Mechanical Keyboard", "Electronics", 85.00),
    (4, "27-inch Monitor", "Electronics", 320.00),
    (5, "USB-C Hub", "Accessories", 45.00),
    (6, "Laptop Stand", "Accessories", 35.00),
    (7, "Noise-Canceling Headphones", "Electronics", 190.00),
    (8, "Ergonomic Chair", "Furniture", 280.00),
    (9, "Standing Desk", "Furniture", 450.00),
    (10, "Desk Lamp", "Furniture", 40.00),
    (11, "Webcam HD", "Electronics", 70.00),
    (12, "Laptop Sleeve", "Accessories", 20.00),
    (13, "Bookshelf", "Furniture", 150.00),
    (14, "Portable SSD 1TB", "Electronics", 110.00),
    (15, "Cable Organizer", "Accessories", 15.00),
]


def generate_sales(num_rows=NUM_SALES, seed=RANDOM_SEED):
    """Create realistic random sales rows: cheap items sell in bigger quantities."""
    rng = random.Random(seed)
    total_days = (END_DATE - START_DATE).days
    sales = []
    for sale_id in range(1, num_rows + 1):
        product_id, _name, _category, unit_price = rng.choice(PRODUCTS)
        if unit_price >= 300:
            quantity = rng.randint(1, 4)
        elif unit_price >= 100:
            quantity = rng.randint(1, 8)
        else:
            quantity = rng.randint(2, 20)
        region = rng.choice(REGIONS)
        sale_date = START_DATE + timedelta(days=rng.randint(0, total_days))
        sales.append((sale_id, product_id, region, quantity, sale_date.isoformat()))
    return sales


def create_database(db_path="sample_sales.db"):
    """Create sample_sales.db with products and sales tables and sample data."""
    # Connect to SQLite (creates the file if it does not exist yet)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Drop existing tables so re-running this script resets the data cleanly
    cursor.execute("DROP TABLE IF EXISTS sales")
    cursor.execute("DROP TABLE IF EXISTS products")

    # Table 1: products catalog
    cursor.execute(
        """
        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            unit_price REAL NOT NULL
        )
        """
    )

    # Table 2: sales transactions linked to products via product_id
    cursor.execute(
        """
        CREATE TABLE sales (
            sale_id INTEGER PRIMARY KEY,
            product_id INTEGER NOT NULL,
            region TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            sale_date TEXT NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(product_id)
        )
        """
    )

    cursor.executemany(
        "INSERT INTO products (product_id, product_name, category, unit_price) VALUES (?, ?, ?, ?)",
        PRODUCTS,
    )

    sales_data = generate_sales()
    cursor.executemany(
        "INSERT INTO sales (sale_id, product_id, region, quantity, sale_date) VALUES (?, ?, ?, ?, ?)",
        sales_data,
    )

    # Save changes and close connection
    conn.commit()
    conn.close()
    print(f"Created '{db_path}' with {len(PRODUCTS)} products and {len(sales_data)} sales (Jan-Dec 2025).")


if __name__ == "__main__":
    create_database()
