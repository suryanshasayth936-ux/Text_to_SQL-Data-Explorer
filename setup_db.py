import sqlite3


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

    # Insert 10 sample products across 3 categories
    products_data = [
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
    ]
    cursor.executemany(
        "INSERT INTO products (product_id, product_name, category, unit_price) VALUES (?, ?, ?, ?)",
        products_data,
    )

    # Insert 36 sample sales rows across 4 regions and multiple months
    sales_data = [
        (1, 1, "North", 3, "2025-01-05"),
        (2, 2, "North", 12, "2025-01-08"),
        (3, 8, "South", 4, "2025-01-12"),
        (4, 3, "East", 7, "2025-01-15"),
        (5, 5, "West", 10, "2025-01-19"),
        (6, 4, "North", 5, "2025-01-23"),
        (7, 9, "South", 2, "2025-01-27"),
        (8, 7, "East", 6, "2025-02-02"),
        (9, 6, "West", 8, "2025-02-06"),
        (10, 1, "South", 2, "2025-02-10"),
        (11, 10, "North", 9, "2025-02-14"),
        (12, 2, "East", 15, "2025-02-18"),
        (13, 3, "West", 5, "2025-02-22"),
        (14, 4, "South", 3, "2025-02-25"),
        (15, 8, "North", 6, "2025-03-01"),
        (16, 1, "East", 4, "2025-03-04"),
        (17, 7, "West", 5, "2025-03-09"),
        (18, 5, "South", 14, "2025-03-13"),
        (19, 9, "North", 3, "2025-03-17"),
        (20, 6, "East", 11, "2025-03-21"),
        (21, 10, "West", 7, "2025-03-25"),
        (22, 2, "South", 20, "2025-04-02"),
        (23, 3, "North", 9, "2025-04-06"),
        (24, 4, "East", 4, "2025-04-11"),
        (25, 1, "West", 5, "2025-04-15"),
        (26, 8, "East", 3, "2025-04-19"),
        (27, 7, "North", 8, "2025-04-23"),
        (28, 9, "West", 2, "2025-04-28"),
        (29, 5, "North", 12, "2025-05-03"),
        (30, 6, "South", 10, "2025-05-08"),
        (31, 10, "East", 6, "2025-05-12"),
        (32, 4, "West", 6, "2025-05-16"),
        (33, 2, "West", 18, "2025-05-20"),
        (34, 3, "South", 8, "2025-05-24"),
        (35, 7, "South", 4, "2025-05-28"),
        (36, 9, "East", 3, "2025-05-30"),
    ]
    cursor.executemany(
        "INSERT INTO sales (sale_id, product_id, region, quantity, sale_date) VALUES (?, ?, ?, ?, ?)",
        sales_data,
    )

    # Save changes and close connection
    conn.commit()
    conn.close()
    print(f"Created '{db_path}' with {len(products_data)} products and {len(sales_data)} sales.")


if __name__ == "__main__":
    create_database()
