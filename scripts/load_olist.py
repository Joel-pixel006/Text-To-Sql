import os
import io
import urllib.request
import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

BASE_URL = "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets"
FILES = {
    "category_translation": f"{BASE_URL}/product_category_name_translation.csv",
    "customers": f"{BASE_URL}/olist_customers_dataset.csv",
    "sellers": f"{BASE_URL}/olist_sellers_dataset.csv",
    "products": f"{BASE_URL}/olist_products_dataset.csv",
    "orders": f"{BASE_URL}/olist_orders_dataset.csv",
    "order_items": f"{BASE_URL}/olist_order_items_dataset.csv",
    "order_payments": f"{BASE_URL}/olist_order_payments_dataset.csv",
    "order_reviews": f"{BASE_URL}/olist_order_reviews_dataset.csv",
}


def load_real_olist_data():
    print("1. Connecting to Supabase PostgreSQL...")
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            print("2. Dropping old sample tables...")
            cur.execute("""
                DROP TABLE IF EXISTS order_reviews, order_payments, order_items,
                orders, products, sellers, customers, category_translation CASCADE;
            """)

            print("3. Creating 8 Olist relational tables...")
            cur.execute("""
                CREATE TABLE category_translation (
                    product_category_name TEXT PRIMARY KEY,
                    product_category_name_english TEXT
                );

                CREATE TABLE customers (
                    customer_id TEXT PRIMARY KEY,
                    customer_unique_id TEXT,
                    customer_zip_code_prefix INT,
                    customer_city TEXT,
                    customer_state VARCHAR(5)
                );

                CREATE TABLE sellers (
                    seller_id TEXT PRIMARY KEY,
                    seller_zip_code_prefix INT,
                    seller_city TEXT,
                    seller_state VARCHAR(5)
                );

                CREATE TABLE products (
                    product_id TEXT PRIMARY KEY,
                    product_category_name TEXT,
                    product_name_lenght FLOAT,
                    product_description_lenght FLOAT,
                    product_photos_qty FLOAT,
                    product_weight_g FLOAT,
                    product_length_cm FLOAT,
                    product_height_cm FLOAT,
                    product_width_cm FLOAT
                );

                CREATE TABLE orders (
                    order_id TEXT PRIMARY KEY,
                    customer_id TEXT REFERENCES customers(customer_id),
                    order_status VARCHAR(20),
                    order_purchase_timestamp TIMESTAMP,
                    order_approved_at TIMESTAMP,
                    order_delivered_carrier_date TIMESTAMP,
                    order_delivered_customer_date TIMESTAMP,
                    order_estimated_delivery_date TIMESTAMP
                );

                CREATE TABLE order_items (
                    order_id TEXT REFERENCES orders(order_id),
                    order_item_id INT,
                    product_id TEXT REFERENCES products(product_id),
                    seller_id TEXT REFERENCES sellers(seller_id),
                    shipping_limit_date TIMESTAMP,
                    price NUMERIC(10, 2),
                    freight_value NUMERIC(10, 2),
                    PRIMARY KEY (order_id, order_item_id)
                );

                CREATE TABLE order_payments (
                    order_id TEXT REFERENCES orders(order_id),
                    payment_sequential INT,
                    payment_type VARCHAR(30),
                    payment_installments INT,
                    payment_value NUMERIC(10, 2)
                );

                CREATE TABLE order_reviews (
                    review_id TEXT,
                    order_id TEXT REFERENCES orders(order_id),
                    review_score INT,
                    review_comment_title TEXT,
                    review_comment_message TEXT,
                    review_creation_date TIMESTAMP,
                    review_answer_timestamp TIMESTAMP
                );
            """)

            load_order = [
                "category_translation",
                "customers",
                "sellers",
                "products",
                "orders",
                "order_items",
                "order_payments",
                "order_reviews",
            ]

            for table in load_order:
                print(f"4. Downloading & streaming '{table}'...")
                with urllib.request.urlopen(FILES[table]) as response:
                    csv_text = response.read().decode("utf-8")

                # HEADER TRUE tells PostgreSQL to skip the first row (column names) automatically
                with cur.copy(f"COPY {table} FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '')") as copy:
                    copy.write(csv_text)

                cur.execute(f"SELECT COUNT(*) FROM {table};")
                row_count = cur.fetchone()[0]
                print(f"   -> Loaded {row_count:,} rows into '{table}'")

        conn.commit()
        print("\nSuccess! All 8 real-world Olist tables are now live in Supabase.")


if __name__ == "__main__":
    load_real_olist_data()